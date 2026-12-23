"""v1.2 expanded symptom dictionary draft (plan 10절 4단계, G3 input).

Picks Kaggle "Diseases and Symptoms" (773 diseases) diseases with at least
MIN_COMBOS unique symptom combinations, collects the symptom columns they use
and maps each column with kaggle773_symptom_map.csv:

    merge -> an existing symptom id (v1.1 or a new one in this map)
    new   -> a new symptom id with a Korean name and synonyms (draft)
    drop  -> not used (too broad, a history item, or not a symptom)

Every v1.1 symptom stays as it is, so the 12 emergency rules keep their ids.
Outputs symptoms_draft.csv and diseases_kept.csv next to this file. The raw
CSV stays in data/raw/ (gitignored).

Usage (from the repository root):
    pip install kagglehub==1.0.3
    python -c "import kagglehub; kagglehub.dataset_download(
        'dhivyeshrk/diseases-and-symptoms-dataset/versions/1',
        output_dir='data/raw/kaggle_diseases_symptoms_773')"
    python data/v12/build_symptom_vocab.py
Dataset: https://www.kaggle.com/datasets/dhivyeshrk/diseases-and-symptoms-dataset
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
RAW_CSV = (
    DATA
    / "raw"
    / "kaggle_diseases_symptoms_773"
    / "Final_Augmented_dataset_Diseases_and_Symptoms.csv"
)
MAP_CSV = HERE / "kaggle773_symptom_map.csv"
# Symptoms the 773 data lacks but an emergency rule needs (review R9, 2026-12-23).
EXTRA_CSV = HERE / "extra_symptoms.csv"
V11_CSV = DATA / "mappings" / "symptoms.csv"
MIN_COMBOS = 20
RISK_FACTORS = {"extra_marital_contacts", "receiving_unsterile_injections", "family_history"}
ACTIONS = {"merge", "new", "drop"}
DRAFT_FIELDS = ["symptom_id", "name_ko", "synonyms_ko", "source", "kaggle_columns", "note"]
ID_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def kept_diseases(raw_csv: Path, min_combos: int = MIN_COMBOS) -> tuple[dict[str, int], set[str]]:
    """Diseases with >= min_combos unique symptom sets, and the columns they use."""
    combos: dict[str, set[tuple[int, ...]]] = defaultdict(set)
    with raw_csv.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        columns = next(reader)[1:]
        for row in reader:
            combos[row[0]].add(tuple(i for i, v in enumerate(row[1:]) if v == "1"))
    kept = {d: len(c) for d, c in combos.items() if len(c) >= min_combos}
    used = {columns[i] for d in kept for combo in combos[d] for i in combo}
    return kept, used


def _as_map(extra_rows) -> list[dict[str, str]]:
    return [
        {**r, "kaggle_column": f"manual:{r['symptom_id']}", "action": "new"} for r in extra_rows
    ]


def validate(
    map_rows: list[dict[str, str]], v11_rows: list[dict[str, str]], extra_rows=()
) -> list[str]:
    """Problems in the map and the manual extras; empty means the draft can be built."""
    map_rows = [*map_rows, *_as_map(extra_rows)]
    errors: list[str] = []
    v11_ids = {r["symptom_id"] for r in v11_rows}
    new_ids: set[str] = set()
    seen_cols: set[str] = set()
    for r in map_rows:
        col, action, sid = r["kaggle_column"], r["action"], r["symptom_id"]
        if col in seen_cols:
            errors.append(f"column mapped twice: {col}")
        seen_cols.add(col)
        if action not in ACTIONS:
            errors.append(f"unknown action {action!r}: {col}")
        if action == "new":
            if not ID_RE.match(sid):
                errors.append(f"bad id {sid!r}: {col}")
            if sid in v11_ids:
                errors.append(f"new id already in v1.1, use merge: {sid}")
            if sid in new_ids:
                errors.append(f"new id twice: {sid}")
            if not r["name_ko"].strip():
                errors.append(f"new id without name_ko: {sid}")
            new_ids.add(sid)
        if action == "drop" and sid:
            errors.append(f"drop with an id: {col}")
        if sid in RISK_FACTORS:
            errors.append(f"risk factor must not be used: {col}")
    for r in map_rows:
        if r["action"] == "merge" and r["symptom_id"] not in v11_ids | new_ids:
            errors.append(f"merge target unknown: {r['kaggle_column']} -> {r['symptom_id']}")

    owner: dict[str, str] = {}
    for r in v11_rows:
        for term in [r["name_ko"], *filter(None, r["synonyms_ko"].split("|"))]:
            owner.setdefault(term.strip(), r["symptom_id"])
    for r in map_rows:
        if r["action"] != "new":
            continue
        for term in [r["name_ko"], *filter(None, r["synonyms_ko"].split("|"))]:
            term = term.strip()
            if term in owner and owner[term] != r["symptom_id"]:
                errors.append(f"term {term!r} in both {owner[term]} and {r['symptom_id']}")
            owner.setdefault(term, r["symptom_id"])
    return errors


def build_rows(
    map_rows: list[dict[str, str]], v11_rows: list[dict[str, str]], extra_rows=()
) -> list[dict[str, str]]:
    """v1.1 rows unchanged first, then new rows; kaggle_columns lists merged columns."""
    cols: dict[str, list[str]] = defaultdict(list)
    for r in map_rows:
        if r["action"] in ("merge", "new"):
            cols[r["symptom_id"]].append(r["kaggle_column"])
    rows = [
        {
            "symptom_id": r["symptom_id"],
            "name_ko": r["name_ko"],
            "synonyms_ko": r["synonyms_ko"],
            "source": "v1.1",
            "kaggle_columns": "|".join(cols.get(r["symptom_id"], [])),
            "note": "",
        }
        for r in v11_rows
    ]
    rows += [
        {
            "symptom_id": r["symptom_id"],
            "name_ko": r["name_ko"],
            "synonyms_ko": r["synonyms_ko"],
            "source": "kaggle773",
            "kaggle_columns": "|".join(cols[r["symptom_id"]]),
            "note": r["note"],
        }
        for r in map_rows
        if r["action"] == "new"
    ]
    rows += [
        {
            "symptom_id": r["symptom_id"],
            "name_ko": r["name_ko"],
            "synonyms_ko": r["synonyms_ko"],
            "source": "manual",
            "kaggle_columns": "",
            "note": r["note"],
        }
        for r in extra_rows
    ]
    return rows


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=RAW_CSV)
    parser.add_argument("--min-combos", type=int, default=MIN_COMBOS)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args(argv)

    map_rows, v11_rows, extra_rows = read_csv(MAP_CSV), read_csv(V11_CSV), read_csv(EXTRA_CSV)
    errors = validate(map_rows, v11_rows, extra_rows)
    kept, used = kept_diseases(args.raw, args.min_combos)
    mapped = {r["kaggle_column"] for r in map_rows}
    errors += [f"column used but not in map: {c}" for c in sorted(used - mapped)]
    errors += [f"column in map but not used: {c}" for c in sorted(mapped - used)]
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    rows = build_rows(map_rows, v11_rows, extra_rows)
    write_csv(args.out / "symptoms_draft.csv", DRAFT_FIELDS, rows)
    write_csv(
        args.out / "diseases_kept.csv",
        ["disease", "unique_combos"],
        [{"disease": d, "unique_combos": n} for d, n in sorted(kept.items())],
    )
    counts = {a: sum(r["action"] == a for r in map_rows) for a in sorted(ACTIONS)}
    print(
        f"diseases kept {len(kept)}, columns {len(used)} {counts}, "
        f"symptoms {len(rows)} (v1.1 {len(v11_rows)} + new {counts['new']} + manual {len(extra_rows)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
