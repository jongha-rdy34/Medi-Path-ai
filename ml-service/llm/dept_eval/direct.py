"""E1: ask Gemini for the department directly (v1.2 plan, hypothesis H4).

The sentence and the department code table only; no symptom dictionary, model or rules. Same
model, fallback and temperature (0) as the service's symptom extraction.

The prompt was fixed on 2026-12-23 before any E1 call (tests/test_dept_eval.py pins its hash).
It is not tuned on results: a different prompt is a different arm, with its own name.
"""

from __future__ import annotations

import csv
import json

from llm.provider import MAPPINGS_DIR

DIRECT_INSTRUCTION = """너는 증상 안내 서비스의 진료과 안내 도우미다. 진단을 하지 않는다.
사용자가 한국어로 쓴 증상 문장을 보고, 처음 찾아가기에 알맞은 진료과를 아래 코드표에서 고른다.
- primary: 가장 알맞은 진료과 코드 하나.
- alternatives: 함께 고려할 만한 진료과 코드. 최대 2개, 없으면 빈 배열. primary와 같은 코드는 넣지 않는다.
- emergency: 지금 바로 119에 연락하거나 응급실에 가야 할 수 있는 위급 신호가 있으면 true, 아니면 false. 위급이면 primary는 24(응급의학과)다.
- 보호자가 아이나 가족의 증상을 적은 문장도 그 사람의 증상으로 본다.
- 코드표에 있는 코드만 쓴다.
- 이름, 주소, 연락처 같은 개인정보는 다루지 않는다.

진료과 코드표 (코드 이름):
{codes}"""
DIRECT_INSTRUCTION_SHA256 = "13d036642c0ab2a3a7a4713cbad7044d68b59c31de486ec29ef648a66ced6414"
MAX_ALTERNATIVES = 2


def department_table() -> list[tuple[str, str]]:
    """(code, name) from data/mappings/departments.csv, the table the service uses."""
    with (MAPPINGS_DIR / "departments.csv").open(encoding="utf-8", newline="") as f:
        return [(r["code"], r["name_ko"]) for r in csv.DictReader(f)]


def department_codes() -> set[str]:
    return {code for code, _ in department_table()}


def instruction() -> str:
    return DIRECT_INSTRUCTION.format(codes="\n".join(f"{c} {n}" for c, n in department_table()))


def schema(codes: set[str]) -> dict:
    enum = sorted(codes)
    return {
        "type": "object",
        "properties": {
            "primary": {"type": "string", "enum": enum},
            "alternatives": {"type": "array", "items": {"type": "string", "enum": enum}},
            "emergency": {"type": "boolean"},
        },
        "required": ["primary", "alternatives", "emergency"],
    }


def _code(value, codes: set[str]) -> str | None:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return None
    value = value.strip()
    if value.isdigit():
        value = value.zfill(2)
    return value if value in codes else None


def parse(text: str | None, codes: set[str]) -> dict:
    """{primary (None if unusable), alternatives (known, distinct, not the primary, <= 2),
    emergency, parsed}. An unusable answer is scored as wrong, never repaired."""
    try:
        data = json.loads(text or "")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return {"primary": None, "alternatives": [], "emergency": False, "parsed": False}
    primary = _code(data.get("primary"), codes)
    alternatives: list[str] = []
    raw_alts = data.get("alternatives")
    for value in raw_alts if isinstance(raw_alts, list) else []:
        code = _code(value, codes)
        if code and code != primary and code not in alternatives:
            alternatives.append(code)
    return {
        "primary": primary,
        "alternatives": alternatives[:MAX_ALTERNATIVES],
        "emergency": data.get("emergency") is True,
        "parsed": True,
    }
