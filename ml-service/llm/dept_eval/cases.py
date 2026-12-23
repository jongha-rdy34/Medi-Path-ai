"""Evaluation sentences: JSONL in, and a converter from the team's xlsx sheet (stdlib only).

One JSON object per line:
    {"id": "D001", "field": "내과", "text": "...", "primary": "01", "allowed": ["23"],
     "emergency": false}

dev50.jsonl is the development set (fictional sentences, answers confirmed by the user on
2026-12-23). The locked set (잠금용100) never enters the repository, a server or a chat: the user
converts it on their own PC and passes the file path. Nothing here prints a sentence.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

DEV_CASES = Path(__file__).with_name("dev50.jsonl")
FIELDS = ("id", "field", "text", "primary", "allowed", "emergency")

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_PKG = {"p": "http://schemas.openxmlformats.org/package/2006/relationships"}
HEADERS = {
    "번호": "id",
    "분야": "field",
    "문장": "text",
    "1순위 코드": "primary",
    "허용 코드": "allowed",
    "위급(Y/N)": "emergency",
}


def load(path: Path) -> list[dict]:
    rows = [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for r in rows:
        missing = [f for f in FIELDS if f not in r]
        if missing:
            raise SystemExit(f"{r.get('id', '?')}: missing {', '.join(missing)}")
    if len({r["id"] for r in rows}) != len(rows):
        raise SystemExit("duplicate ids in the case file")
    return rows


def _text(el) -> str:
    return "".join(t.text or "" for t in el.iter(f"{{{_NS['m']}}}t"))


def _sheet_rows(path: Path, sheet: str) -> list[dict[str, str]]:
    """Rows of one sheet as {column letter: text}."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.findall("m:si", _NS)]
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rid = next((s.get(_REL) for s in wb.find("m:sheets", _NS) if s.get("name") == sheet), None)
        if rid is None:
            raise SystemExit(f"sheet not found: {sheet}")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next(
            r.get("Target") for r in rels.findall("p:Relationship", _PKG) if r.get("Id") == rid
        )
        target = target.lstrip("/")
        target = target if target.startswith("xl/") else f"xl/{target}"
        data = ET.fromstring(z.read(target)).find("m:sheetData", _NS)
        rows = []
        for row in data:
            cells = {}
            for c in row:
                col = re.match(r"[A-Z]+", c.get("r", "")).group(0)
                kind, v = c.get("t"), c.find("m:v", _NS)
                if kind == "s" and v is not None:
                    cells[col] = shared[int(v.text)]
                elif kind == "inlineStr":
                    cells[col] = _text(c)
                elif v is not None:
                    cells[col] = v.text or ""
            rows.append(cells)
        return rows


def _code(value: str) -> str:
    value = value.strip()
    value = value.removesuffix(".0")  # a number cell
    return value.zfill(2) if value.isdigit() else value


def convert(xlsx: Path, sheet: str, out: Path) -> int:
    """Writes the sheet's filled rows as JSONL; prints counts only. Returns the row count."""
    from llm.dept_eval.direct import department_codes

    rows = _sheet_rows(Path(xlsx), sheet)
    if not rows:
        raise SystemExit("empty sheet")
    columns = {
        col: HEADERS[name.strip()] for col, name in rows[0].items() if name.strip() in HEADERS
    }
    if set(columns.values()) != set(HEADERS.values()):
        raise SystemExit(f"header must have: {', '.join(HEADERS)}")
    codes = department_codes()
    cases, skipped = [], 0
    for cells in rows[1:]:
        r = {key: (cells.get(col) or "").strip() for col, key in columns.items()}
        if not r["text"]:
            skipped += 1
            continue
        allowed = [_code(c) for c in r["allowed"].replace("，", ",").split(",") if c.strip()]
        case = {
            "id": r["id"],
            "field": r["field"],
            "text": r["text"],
            "primary": _code(r["primary"]),
            "allowed": allowed,
            "emergency": r["emergency"].upper() == "Y",
        }
        bad = [c for c in [case["primary"], *allowed] if c not in codes]
        if bad or r["emergency"].upper() not in ("Y", "N"):
            raise SystemExit(f"{case['id']}: unknown department code or Y/N value")
        cases.append(case)
    if len({c["id"] for c in cases}) != len(cases):
        raise SystemExit("duplicate ids in the sheet")
    Path(out).write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8"
    )
    emergencies = sum(c["emergency"] for c in cases)
    print(f"wrote {len(cases)} cases ({emergencies} emergency, {skipped} empty rows skipped)")
    return len(cases)
