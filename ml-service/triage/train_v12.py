"""v1.2 E3: retrain the triage model on the Kaggle 773 data with the expanded dictionary draft.

Usage (from ml-service/, after the data/v12 steps; the raw CSV is in data/raw/):
    python -m triage.train_v12            # models/v12-773-draft.joblib and .metrics.json

- Diseases: the 512 in data/v12/diseases_kept.csv. Disease id = the name in snake_case.
- Symptoms: Kaggle columns mapped by data/v12/kaggle773_symptom_map.csv (merge/new; drop is
  ignored). Features = data/v12/symptoms_draft.csv without the 3 risk factors.
- Split per disease over unique combinations: test_frac to test (diseases with fewer than
  MIN_FOR_TEST combinations stay in training only). Training rows are capped per disease so the
  big diseases do not swamp the small ones, then get one symptom-dropout copy each (T30 C-2).
- Department: the summed probability per department of data/v12/disease_department_reviewed.csv (user-reviewed).
Same seed -> same model. The model is a draft for evaluation; production keeps dropout-2026.11.0.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression

from triage.data import (
    RISK_FACTORS,
    Row,
    augment_with_dropout,
    make_short_set,
    symptom_id_from_column,
)
from triage.model import TriageModel, top_k_accuracy

REPO = Path(__file__).resolve().parents[2]
V12 = REPO / "data" / "v12"
RAW = (
    REPO / "data/raw/kaggle_diseases_symptoms_773/Final_Augmented_dataset_Diseases_and_Symptoms.csv"
)
MAP_CSV = V12 / "kaggle773_symptom_map.csv"
KEPT_CSV = V12 / "diseases_kept.csv"
DRAFT_CSV = V12 / "symptoms_draft.csv"
DEPT_CSV = V12 / "disease_department_reviewed.csv"
MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
VERSION = "v12-773-draft"
TEST_FRAC = 0.1
MIN_FOR_TEST = 5
MAX_PER_DISEASE = 300


def load_773(raw: Path, map_csv: Path, kept_csv: Path) -> list[Row]:
    with map_csv.open(encoding="utf-8", newline="") as f:
        mapping = {r["kaggle_column"]: r for r in csv.DictReader(f)}
    with kept_csv.open(encoding="utf-8", newline="") as f:
        kept = {r["disease"] for r in csv.DictReader(f)}
    rows: list[Row] = []
    with raw.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        columns = [
            (i, mapping[c]["symptom_id"])
            for i, c in enumerate(header)
            if i and c in mapping and mapping[c]["action"] != "drop"
        ]
        for record in reader:
            if record[0] in kept:
                symptoms = frozenset(sid for i, sid in columns if record[i] == "1")
                if symptoms:
                    rows.append((symptoms, symptom_id_from_column(record[0])))
    return list(dict.fromkeys(rows))


def split(rows: list[Row], seed: int, test_frac: float = TEST_FRAC) -> tuple[list[Row], list[Row]]:
    by_disease: dict[str, list[Row]] = defaultdict(list)
    for row in dict.fromkeys(rows):
        by_disease[row[1]].append(row)
    rng = random.Random(seed)
    train, test = [], []
    for disease in sorted(by_disease):
        group = sorted(by_disease[disease], key=lambda r: sorted(r[0]))
        rng.shuffle(group)
        n = max(1, round(len(group) * test_frac)) if len(group) >= MIN_FOR_TEST else 0
        test += group[:n]
        train += group[n:]
    return train, test


def cap(rows: list[Row], max_per_disease: int, seed: int) -> list[Row]:
    by_disease: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_disease[row[1]].append(row)
    rng = random.Random(seed)
    out: list[Row] = []
    for disease in sorted(by_disease):
        group = by_disease[disease]
        out += group if len(group) <= max_per_disease else rng.sample(group, max_per_disease)
    return out


def _sparse(sets: list[frozenset[str]], features: list[str]) -> sparse.csr_matrix:
    index = {s: i for i, s in enumerate(features)}
    rows, cols = [], []
    for r, symptoms in enumerate(sets):
        for s in symptoms:
            if s in index:
                rows.append(r)
                cols.append(index[s])
    data = np.ones(len(rows), dtype=np.float64)
    return sparse.csr_matrix((data, (rows, cols)), shape=(len(sets), len(features)))


def fit(rows: list[Row], vocab: list[str], version: str) -> TriageModel:
    features = [s for s in vocab if s not in RISK_FACTORS]
    estimator = LogisticRegression(C=1.0, max_iter=1000, random_state=0)
    estimator.fit(_sparse([r[0] for r in rows], features), [r[1] for r in rows])
    return TriageModel(version=version, features=features, vocab=list(vocab), estimator=estimator)


def load_dept_map(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as f:
        return {
            symptom_id_from_column(r["disease"]): r["department_code"]
            for r in csv.DictReader(f)
            if r["department_code"]
        }


def department(
    preds: list[tuple[str, float]], dept: dict[str, str]
) -> tuple[str | None, float | None]:
    """The department with the largest summed probability over the given predictions."""
    scores: dict[str, float] = defaultdict(float)
    for disease, p in preds:
        if disease in dept:
            scores[dept[disease]] += p
    if not scores:
        return None, None
    code = max(sorted(scores), key=lambda c: scores[c])
    return code, scores[code]


def department_accuracy(model: TriageModel, rows: list[Row], dept: dict[str, str]) -> float:
    n = len(model.estimator.classes_)
    hits = sum(department(model.predict(sorted(s), n)[0], dept)[0] == dept.get(d) for s, d in rows)
    return hits / len(rows) if rows else 0.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-per-disease", type=int, default=MAX_PER_DISEASE)
    parser.add_argument("--version", default=VERSION)
    parser.add_argument("--out", type=Path, default=MODELS_DIR)
    args = parser.parse_args(argv)

    rows = load_773(RAW, MAP_CSV, KEPT_CSV)
    with DRAFT_CSV.open(encoding="utf-8", newline="") as f:
        vocab = [r["symptom_id"] for r in csv.DictReader(f)]
    train, test = split(rows, seed=args.seed)
    fit_rows = augment_with_dropout(
        cap(train, args.max_per_disease, seed=args.seed),
        seed=args.seed,
        variants=1,
        short_sizes=(2,),
    )
    model = fit(fit_rows, vocab, version=args.version)
    short = make_short_set(test, seed=args.seed, per_row=1)
    dept = load_dept_map(DEPT_CSV)
    report = {
        "split": {
            "unique_combinations": len(rows),
            "diseases": len({d for _, d in rows}),
            "train": len(train),
            "test": len(test),
            "train_rows_after_cap_and_augment": len(fit_rows),
            "features": len(model.features),
            "seed": args.seed,
            "max_per_disease": args.max_per_disease,
        },
        "metrics": {
            name: {
                "rows": len(part),
                "top1": round(top_k_accuracy(model, part, 1), 4),
                "top3": round(top_k_accuracy(model, part, 3), 4),
                "department_top1": round(department_accuracy(model, part, dept), 4),
            }
            for name, part in (("group_test", test), ("short_test", short))
        },
    }
    path = model.save(args.out)
    metrics = args.out / f"{args.version}.metrics.json"
    metrics.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"model: {path}\nmetrics: {metrics}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
