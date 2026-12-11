"""Paths and settings for the triage retrain pipeline (T53).

Every value can be overridden with an environment variable, so the same code runs from the CLI
(venv) and inside the Airflow container (compose `pipeline` profile).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(os.environ.get("MEDIPATH_REPO", Path(__file__).resolve().parents[2]))
ML_SERVICE = REPO / "ml-service"
DATA_SCRIPTS = REPO / "data" / "scripts"
for p in (ML_SERVICE, DATA_SCRIPTS):  # reuse triage.* and download.py as they are
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

RAW_DIR = Path(os.environ.get("RAW_DIR", REPO / "data" / "raw"))
TRAINING_CSV = RAW_DIR / "kaggle_disease_prediction" / "Training.csv"
DISEASE_DEPARTMENT_CSV = REPO / "data" / "mappings" / "disease_department.csv"
SYMPTOMS_CSV = REPO / "data" / "mappings" / "symptoms.csv"
MODELS_DIR = Path(os.environ.get("MODELS_DIR", ML_SERVICE / "models"))
OUT_DIR = Path(os.environ.get("PIPELINE_OUT", REPO / "pipeline" / "out"))
REGISTRY = MODELS_DIR / "registry.json"

# Pinned Kaggle file (data/raw/MANIFEST.json,
# kaushil268/disease-prediction-using-machine-learning v1)
TRAINING_CSV_SHA256 = "4ec0d80a829b1588b5b3290d29051017783992bec8331c93255a41660aa43f58"

SEED = int(os.environ.get("RETRAIN_SEED", "42"))
# The model the service runs by default (ml-service/app/main.py DEFAULT_MODEL_VERSION).
CURRENT_VERSION = os.environ.get("MODEL_VERSION", "dropout-2026.11.0")


@dataclass(frozen=True)
class PromotionRule:
    """A new model is a promotion *candidate* only if, on the same evaluation sets,
    `metric` is not lower than the current model by more than `tolerance` on every set in
    `sets`, and short_test `metric` is at least `min_short`. Nothing is switched automatically."""

    metric: str = "top3"
    sets: tuple[str, ...] = ("group_test", "noise_test", "short_test")
    tolerance: float = 0.0
    min_short: float = 0.90

    @classmethod
    def from_env(cls) -> PromotionRule:
        return cls(
            metric=os.environ.get("PROMOTE_METRIC", cls.metric),
            tolerance=float(os.environ.get("PROMOTE_TOLERANCE", cls.tolerance)),
            min_short=float(os.environ.get("PROMOTE_MIN_SHORT", cls.min_short)),
        )
