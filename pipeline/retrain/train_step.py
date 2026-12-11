"""train: fit the existing TriageModel (triage.model) on the `fit` set and save it by version."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path

from triage.data import load_vocab
from triage.model import TriageModel

from retrain import config


def version_name(day: date, run_id: str) -> str:
    """dropout-YYYY.MM.DD-<6 chars of the run>. Airflow run ids start with "manual__" or
    "scheduled__", so a hex id uses its first 6 chars and any other id its sha256 prefix."""
    tag = (
        run_id[:6]
        if re.fullmatch(r"[0-9a-f]{6,}", run_id)
        else (hashlib.sha256(run_id.encode()).hexdigest()[:6])
    )
    return f"dropout-{day:%Y.%m.%d}-{tag}"


def train_model(fit_rows, version: str, models_dir: Path = config.MODELS_DIR) -> TriageModel:
    model = TriageModel.fit(fit_rows, load_vocab(config.SYMPTOMS_CSV), version=version)
    model.save(Path(models_dir))
    return model
