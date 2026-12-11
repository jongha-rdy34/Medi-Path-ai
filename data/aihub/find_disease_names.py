"""Find AI Hub disease names that may be one of our diseases under another name (2026-12-10).

Some of our 41 diseases had no AI Hub match (allergy, gastroenteritis, common_cold, ...): most
likely the names differ (감기 vs 급성 비인두염). This lists AI Hub disease names that contain a
keyword, with their answer counts, so a person can add the right one to ALIASES in compare_kaggle.py.

Input is the count table from build_dept_table.py; output is disease names and counts only
(no answer text). Run where the data is (locally or Colab):

    python data/aihub/find_disease_names.py data/aihub/out/aihub_disease_department_counts.csv
    python data/aihub/find_disease_names.py counts.csv --keyword 비인두 --keyword 장염
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

# Keywords for the diseases that were not matched in the 2026-12-10 check.
DEFAULT_KEYWORDS = [
    "알레르기", "allerg",
    "담즙", "cholesta",
    "장염", "위장", "gastroenter", "enteritis",
    "경추", "목디스크", "cervical",
    "황달", "jaundice",
    "간염", "hepatitis", "간질환",
    "감기", "비인두", "상기도", "cold", "nasopharyng",
    "치핵", "치질", "hemorrhoid", "piles",
]  # fmt: skip


def find_candidates(counts_csv: Path, keywords: list[str]) -> list[tuple[str, str, str, int]]:
    """[(keyword, disease_kor, disease_eng, answers)] for every disease whose name contains it."""
    totals: Counter = Counter()
    with Path(counts_csv).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            totals[(r["disease_kor"], r["disease_eng"])] += int(r["count"])
    found = []
    for kw in keywords:
        k = kw.lower().replace(" ", "")
        for (kor, eng), n in sorted(totals.items(), key=lambda kv: -kv[1]):
            if k in kor.replace(" ", "").lower() or k in eng.replace(" ", "").lower():
                found.append((kw, kor, eng, n))
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("counts_csv", type=Path)
    ap.add_argument("--keyword", action="append", help="repeatable; default: built-in list")
    args = ap.parse_args()
    for kw, kor, eng, n in find_candidates(args.counts_csv, args.keyword or DEFAULT_KEYWORDS):
        print(f"{kw}\t{kor}\t{eng}\t{n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
