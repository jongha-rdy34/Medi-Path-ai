"""v1.2 disease -> department mapping draft from HIRA disease statistics.

For each disease in disease_kcd_map.csv, sums the 2025 patient counts of its
KCD 3-character codes per department in the two HIRA files (clinics by
displayed specialty, hospitals by department), keeps only departments we
guide users to, and takes the largest share as the department, plus up to
two alternatives with at least ALT_MIN_SHARE.

Data: 건강보험심사평가원, 의원급 표시과목별·병원급 이상 진료과목별 상병 통계,
2025-12-31 기준 (공공누리 제1유형, 출처 표시). Raw files stay in data/raw/hira/.

Usage (from the repository root):
    python data/v12/build_department_map.py
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
RAW = [
    DATA / "raw" / "hira" / "clinic_20251231.csv",
    DATA / "raw" / "hira" / "hospital_20251231.csv",
]
KCD_MAP = HERE / "disease_kcd_map.csv"
HIRA_MAP = HERE / "hira_department_map.csv"
DEPARTMENTS = DATA / "mappings" / "departments.csv"
OUT = HERE / "disease_department_draft.csv"

# 일반의, 영상의학과, 방사선종양학과, 병리과, 진단검사의학과, 결핵과, 핵의학과,
# 직업환경의학과, 예방의학과: not a department a user is sent to.
NOT_GUIDED = {"00", "16", "17", "18", "19", "20", "22", "25", "26"}
ALT_MIN_SHARE = 0.15
MAX_ALTS = 2
FEW_PATIENTS = 100
WEAK_TOP_SHARE = 0.40
KCD3 = re.compile(r"^[A-Z][0-9]{2}$")
FIELDS = [
    "disease",
    "name_ko",
    "kcd3",
    "department_code",
    "alt_department_codes",
    "shares",
    "patients",
    "flag",
    "review_status",
]


def read_csv(path: Path, encoding: str = "utf-8") -> list[dict[str, str]]:
    with path.open(newline="", encoding=encoding) as f:
        return list(csv.DictReader(f))


def load_counts(paths: list[Path], dept_map: dict[str, str]) -> dict[str, dict[str, int]]:
    """KCD3 -> department code -> patients, over all files. '' codes are skipped."""
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for path in paths:
        with path.open(newline="", encoding="cp949") as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                dept, code, patients = row[1].strip(), row[2].strip(), int(row[3])
                if dept not in dept_map:
                    raise ValueError(f"{path.name}: unknown HIRA department {dept!r}")
                if dept_map[dept]:
                    counts[code][dept_map[dept]] += patients
    return {code: dict(by_dept) for code, by_dept in counts.items()}


def assign(codes: list[str], counts: dict[str, dict[str, int]]) -> dict[str, object]:
    by_dept: dict[str, int] = defaultdict(int)
    for code in codes:
        for dept, n in counts.get(code, {}).items():
            if dept not in NOT_GUIDED:
                by_dept[dept] += n
    total = sum(by_dept.values())
    if not total:
        return {
            "department_code": "",
            "alt_department_codes": "",
            "shares": "",
            "patients": 0,
            "flag": "no_hira_rows",
        }
    ranked = sorted(by_dept.items(), key=lambda kv: (-kv[1], kv[0]))
    shares = [(d, n / total) for d, n in ranked]
    alts = [d for d, s in shares[1:] if s >= ALT_MIN_SHARE][:MAX_ALTS]
    flags = []
    if total < FEW_PATIENTS:
        flags.append("few_patients")
    if shares[0][1] < WEAK_TOP_SHARE:
        flags.append("top_share_below_40")
    return {
        "department_code": shares[0][0],
        "alt_department_codes": "|".join(alts),
        "shares": "|".join(f"{d}:{round(s * 100)}%" for d, s in shares[: 1 + MAX_ALTS]),
        "patients": total,
        "flag": "|".join(flags),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, nargs="+", default=RAW)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    dept_map = {r["hira_department"]: r["department_code"] for r in read_csv(HIRA_MAP)}
    try:
        counts = load_counts(args.raw, dept_map)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    rows = []
    for r in read_csv(KCD_MAP):
        codes = r["kcd3"].split("|")
        rows.append(
            {
                "disease": r["disease"],
                "name_ko": r["name_ko"],
                "kcd3": r["kcd3"],
                **assign(codes, counts),
                "review_status": "draft",
            }
        )
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    by_dept: dict[str, int] = defaultdict(int)
    for row in rows:
        by_dept[row["department_code"] or "-"] += 1
    flagged = sum(bool(row["flag"]) for row in rows)
    print(f"diseases {len(rows)}, flagged {flagged}, by department {dict(sorted(by_dept.items()))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
