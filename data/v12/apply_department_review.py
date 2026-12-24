"""Apply the user's review (2026-12-24) to the v1.2 department mapping draft.

    python data/v12/apply_department_review.py      # writes disease_department_reviewed.csv

- department_review.csv: per-disease overrides (department_code, alt_department_codes) and the
  caution tier ("주의": not an emergency now, may become one; see a doctor soon).
- A caution disease also lists 24 (응급의학과) among its alternatives.
- Every cancer (a KCD code starting with C) is caution and name_notice=Y even if not listed:
  when it is a top candidate it is shown with a notice that this is not a doctor's judgment
  (user decision 2026-12-24, replacing the earlier "never shown").
The draft stays as built from the HIRA statistics, so it can be rebuilt without losing the review.
"""

from __future__ import annotations

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRAFT = HERE / "disease_department_draft.csv"
REVIEW = HERE / "department_review.csv"
OUT = HERE / "disease_department_reviewed.csv"
EMERGENCY = "24"
REVIEW_FIELDS = ("disease", "caution", "caution_reason", "caution_condition", "condition_symptoms",
                 "guidance", "department_code", "alt_department_codes", "note")  # fmt: skip
ADDED = ("caution", "caution_reason", "caution_condition", "condition_symptoms", "guidance",
         "name_notice")  # fmt: skip


def is_cancer(kcd3: str) -> bool:
    return any(code.startswith("C") for code in kcd3.split("|") if code)


def apply(draft: list[dict], review: list[dict]) -> list[dict]:
    by_disease = {r["disease"]: r for r in review}
    unknown = set(by_disease) - {r["disease"] for r in draft}
    if unknown:
        raise SystemExit(f"not in the draft: {', '.join(sorted(unknown))}")
    out = []
    for row in draft:
        rv = by_disease.get(row["disease"], {})
        new = {k: v for k, v in row.items() if k != "review_status"}
        if rv.get("department_code"):
            new["department_code"] = rv["department_code"]
            new["alt_department_codes"] = rv.get("alt_department_codes", "")
        for k in ADDED[:-1]:
            new[k] = rv.get(k, "")
        new["name_notice"] = ""
        if is_cancer(row["kcd3"]):
            new["caution"], new["name_notice"] = "Y", "Y"
            new["caution_reason"] = new["caution_reason"] or "malignancy"
        alts = [c for c in new["alt_department_codes"].split("|") if c]
        if new["caution"] == "Y" and EMERGENCY not in (new["department_code"], *alts):
            alts.append(EMERGENCY)
        new["alt_department_codes"] = "|".join(alts)
        new["review_status"] = "reviewed"
        out.append(new)
    return out


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main() -> int:
    rows = apply(_read(DRAFT), _read(REVIEW))
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    caution = sum(r["caution"] == "Y" for r in rows)
    notice = sum(r["name_notice"] == "Y" for r in rows)
    print(f"wrote {OUT.name}: {len(rows)} diseases, caution {caution}, name notices {notice}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
