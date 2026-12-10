"""Synthetic Kaggle-shaped data (no real data in tests): one-hot symptom columns, `prognosis`,
then an empty trailing column, like Training.csv. Duplicate rows are included on purpose."""

from __future__ import annotations

import csv
import os
import random
import shutil
from pathlib import Path

import pytest

from retrain import config

LABELS = ["Fungal infection", "Allergy", "GERD", "Drug Reaction", "AIDS", "Acne"]


def _vocab() -> list[str]:
    with config.SYMPTOMS_CSV.open(encoding="utf-8") as f:
        return [r["symptom_id"] for r in csv.DictReader(f)]


@pytest.fixture(scope="session")
def training_csv(tmp_path_factory) -> Path:
    vocab = [s for s in _vocab() if s not in ("family_history",)][:40]
    rng = random.Random(7)
    path = tmp_path_factory.mktemp("raw") / "Training.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([*vocab, "prognosis", ""])
        for label in LABELS:
            base = rng.sample(vocab, 6)
            combos = []
            for _ in range(6):
                extra = rng.sample([s for s in vocab if s not in base], 2)
                combos.append(set(rng.sample(base, 4)) | set(extra))
            for combo in combos + combos[:3]:  # duplicates, removed by dedupe
                w.writerow([*("1" if s in combo else "0" for s in vocab), label, ""])
    return path


def spark_available() -> bool:
    return shutil.which("java") is not None or bool(os.environ.get("JAVA_HOME"))


@pytest.fixture(scope="session")
def spark():
    if not spark_available():
        if os.environ.get("PIPELINE_REQUIRE_SPARK"):
            pytest.fail("Java not found but PIPELINE_REQUIRE_SPARK is set")
        pytest.skip("Spark needs Java")
    from retrain.spark_trainset import spark_session

    session = spark_session()
    yield session
    session.stop()
