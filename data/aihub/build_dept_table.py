"""AI Hub 「초거대 AI 헬스케어 질의응답 데이터」 answers -> aggregated count tables (2026-12-09).

Reads every answer JSON (1 file = 1 answer) one at a time from a folder, a .zip, or the split parts
AI Hub ships (VL.zip.part0, part1, ...; give the first, the rest are found) without unpacking, so
~245k files need only a few MB of memory (see _input.py), and writes two count tables:

  aihub_disease_department_counts.csv : disease_kor, disease_eng, disease_category, department, count
  aihub_disease_intention_counts.csv  : disease_kor, intention, count

Only names and counts are written: never the answer text. The data and these tables stay out of
the repository (data/aihub/out/ is gitignored; AI Hub terms). Run where the data is (Colab):

    python data/aihub/build_dept_table.py /content/drive/MyDrive/aihub/VL.zip.part0 --out data/aihub/out
    # Windows PowerShell
    python data/aihub/build_dept_table.py "D:\\aihub\\VL.zip.part0" --out data/aihub/out
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from _input import AihubInputError, iter_json_docs

DEFAULT_OUT = Path(__file__).resolve().parent / "out"
HIRA_MAP = Path(__file__).resolve().parents[1] / "mappings" / "aihub_department_to_hira.csv"
DEPT_FILE = "aihub_disease_department_counts.csv"
INTENT_FILE = "aihub_disease_intention_counts.csv"


def normalize_department(name: str) -> str:
    """'가정 의학과 ' -> '가정의학과' (spaces vary between files)."""
    return re.sub(r"\s+", "", name or "")


def known_departments(path: Path = HIRA_MAP) -> set[str]:
    """Single department names from the AI Hub -> HIRA table (compound and invalid rows left out)."""
    with Path(path).open(encoding="utf-8", newline="") as f:
        return {
            normalize_department(r["aihub_department"])
            for r in csv.DictReader(f)
            if r.get("kind", "") not in ("compound", "invalid")
        }


def split_department(name: str, known: set[str]) -> list[str]:
    """'소화기내과가정의학과' -> ['소화기내과', '가정의학과'] when the whole name is a run of known
    department names (2026-12-10: AI Hub has a few glued names). Otherwise the name stays whole."""
    if not name or name in known:
        return [name]
    best: dict[int, list[str]] = {0: []}  # end index -> fewest parts covering name[:end]
    for end in range(1, len(name) + 1):
        for start in range(end):
            part = name[start:end]
            if start in best and part in known:
                cand = best[start] + [part]
                if end not in best or len(cand) < len(best[end]):
                    best[end] = cand
    parts = best.get(len(name))
    return parts if parts and len(parts) > 1 else [name]


def build_tables(source: Path, known: set[str] | None = None):
    """Returns (department counts, intention counts, stats). Unreadable files are skipped.

    `source`: answers folder, .zip, or any one of the split parts (VL.zip.part0 ...).
    Glued names ('소화기내과가정의학과') are split into the known departments they are made of."""
    known = known_departments() if known is None else known
    dept: Counter = Counter()
    intent: Counter = Counter()
    stats = {"files": 0, "answers": 0, "skipped": 0}
    for _, raw in iter_json_docs(source):
        stats["files"] += 1
        try:
            doc = json.loads(raw.decode("utf-8-sig"))
            name = doc["disease_name"]
            kor, eng = (name.get("kor") or "").strip(), (name.get("eng") or "").strip()
            category = (doc.get("disease_category") or "").strip()
            departments = doc.get("department") or []
            if isinstance(departments, str):
                departments = [departments]
        except (ValueError, KeyError, TypeError, AttributeError):
            stats["skipped"] += 1
            continue
        stats["answers"] += 1
        names = (
            part
            for x in departments
            if x
            for part in split_department(normalize_department(x), known)
        )
        for d in dict.fromkeys(names):
            dept[(kor, eng, category, d)] += 1
        intent[(kor, (doc.get("intention") or "").strip())] += 1
    return dept, intent, stats


def write_tables(dept: Counter, intent: Counter, stats: dict, out: Path) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / DEPT_FILE).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["disease_kor", "disease_eng", "disease_category", "department", "count"])
        for key, n in sorted(dept.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][3])):
            w.writerow([*key, n])
    with (out / INTENT_FILE).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["disease_kor", "intention", "count"])
        for key, n in sorted(intent.items()):
            w.writerow([*key, n])
    (out / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "source", type=Path, help="answers folder, .zip, or the first split part (VL.zip.part0)"
    )
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    try:
        dept, intent, stats = build_tables(args.source)
    except AihubInputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    write_tables(dept, intent, stats, args.out)
    diseases = len({k[0] for k in dept})
    print(
        f"files={stats['files']} answers={stats['answers']} skipped={stats['skipped']} "
        f"diseases={diseases} departments={len({k[3] for k in dept})} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
