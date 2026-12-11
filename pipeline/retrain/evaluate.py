"""evaluate: Top-1/Top-3 of the new and the current model on the same evaluation sets."""

from __future__ import annotations

from pathlib import Path

from triage.model import TriageModel, top_k_accuracy

from retrain import config

EVAL_SETS = ("group_test", "noise_test", "short_test")
_SET_SOURCE = {"group_test": "test", "noise_test": "noise_test", "short_test": "short_test"}


def evaluate_model(model: TriageModel, sets: dict[str, list]) -> dict[str, dict]:
    out = {}
    for name in EVAL_SETS:
        rows = sets[_SET_SOURCE[name]]
        out[name] = {
            "rows": len(rows),
            "top1": round(top_k_accuracy(model, rows, 1), 4),
            "top3": round(top_k_accuracy(model, rows, 3), 4),
        }
    return out


def load_current(
    version: str = config.CURRENT_VERSION, models_dir: Path = config.MODELS_DIR
) -> tuple[TriageModel, bool]:
    """The model the service runs (MODEL_VERSION). If its file is not in the models folder (fresh
    checkout), it is rebuilt exactly as the deploy guide does (python -m triage.train)."""
    path = Path(models_dir) / f"{version}.joblib"
    if path.is_file():
        return TriageModel.load(path), False
    if not version.startswith("dropout-2026.11.0"):
        raise FileNotFoundError(f"current model file not found: {path}")
    from triage.train import train_and_evaluate

    report = train_and_evaluate(
        config.TRAINING_CSV,
        config.DISEASE_DEPARTMENT_CSV,
        config.SYMPTOMS_CSV,
        version=version,
        seed=config.SEED,
        augment="dropout",
    )
    model = report["model"]
    model.save(Path(models_dir))
    return model, True
