"""One masking rule for everything we store (2026-12-11 privacy rules, AGENTS.md section 4).

Evidence spans, app feedback and consented raw text are masked with `mask()` before they are
written anywhere (DB, Redis, HDFS). Covered: phone numbers, e-mail addresses, resident
registration numbers, card numbers and detailed street addresses (road name + number,
building/unit numbers, lot numbers). A district name alone ("강남구") stays: the service may
keep the district (SPEC section 6). Order matters: longer number shapes first.
"""

from __future__ import annotations

import re

_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("[이메일]", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("[주민번호]", re.compile(r"(?<!\d)\d{6}\s?-?\s?[1-8]\d{6}(?!\d)")),
    ("[카드번호]", re.compile(r"(?<!\d)\d{4}(?:[\s-]?\d{4}){3}(?!\d)")),
    (
        "[전화번호]",
        re.compile(r"(?:\+82[\s-]?|(?<!\d)0)\d{1,2}[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)"),
    ),
    (
        "[주소]",
        re.compile(
            r"[가-힣0-9]+(?:로|길)\s?\d+(?:-\d+)?(?:번길\s?\d+(?:-\d+)?)?"  # road address
            r"|\d+동\s?\d+호"  # apartment building and unit
            r"|\d+(?:-\d+)?번지"  # lot number
        ),
    ),
]


def mask(text: str | None) -> str:
    out = text or ""
    for token, pattern in _RULES:
        out = pattern.sub(token, out)
    return out
