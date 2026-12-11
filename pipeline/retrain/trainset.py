"""Training/evaluation sets: the pure-Python reference (same calls as triage.train) and their
on-disk form. The Spark build (spark_trainset.py) must produce exactly these sets.

Sets: train, val, test (group split by unique combination), fit (train+val + symptom dropout,
what the model is trained on), noise_test, short_test.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from triage.data import (
    augment_with_dropout,
    dedupe,
    group_split,
    load_label_map,
    load_one_hot_csv,
    load_vocab,
    make_noise_set,
    make_short_set,
)

from retrain import config

SET_NAMES = ("train", "val", "test", "fit", "noise_test", "short_test")


def derive_sets(unique_rows, vocab: list[str], seed: int) -> dict[str, list]:
    """Seeded steps shared by both builds, in the order triage.train applies them."""
    train, val, test = group_split(unique_rows, seed=seed)
    return {
        "train": train,
        "val": val,
        "test": test,
        "fit": augment_with_dropout(train + val, seed=seed),
        "noise_test": make_noise_set(test, vocab, seed=seed),
        "short_test": make_short_set(test, seed=seed),
    }


def build_reference(
    training_csv: Path = config.TRAINING_CSV,
    disease_department_csv: Path = config.DISEASE_DEPARTMENT_CSV,
    symptoms_csv: Path = config.SYMPTOMS_CSV,
    seed: int = config.SEED,
) -> dict[str, list]:
    rows = load_one_hot_csv(training_csv, load_label_map(disease_department_csv))
    return derive_sets(dedupe(rows), load_vocab(symptoms_csv), seed)


def _line(row) -> str:
    symptoms, disease = row
    return json.dumps({"symptoms": sorted(symptoms), "disease": disease}, sort_keys=True)


def digest(rows) -> str:
    """Order-sensitive: training row order is part of what must match."""
    h = hashlib.sha256()
    for row in rows:
        h.update(_line(row).encode() + b"\n")
    return h.hexdigest()


def summary(sets: dict[str, list]) -> dict[str, dict]:
    return {name: {"rows": len(sets[name]), "sha256": digest(sets[name])} for name in SET_NAMES}


def write_sets(sets: dict[str, list], directory: Path) -> dict[str, dict]:
    directory.mkdir(parents=True, exist_ok=True)
    for name in SET_NAMES:
        with (directory / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(_line(r) + "\n" for r in sets[name])
    info = summary(sets)
    (directory / "sets.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def read_set(directory: Path, name: str) -> list:
    rows = []
    for line in (directory / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        rows.append((frozenset(d["symptoms"]), d["disease"]))
    return rows
