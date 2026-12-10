"""The whole run through the step functions the CLI and the DAG call (synthetic data)."""

import json

import pytest

from retrain import config, steps


@pytest.fixture
def env(tmp_path, training_csv, monkeypatch):
    raw = tmp_path / "raw" / "kaggle_disease_prediction"
    raw.mkdir(parents=True)
    (raw / "Training.csv").write_bytes(training_csv.read_bytes())
    from retrain.ingest import sha256

    monkeypatch.setattr(config, "TRAINING_CSV_SHA256", sha256(training_csv))
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(config, "TRAINING_CSV", raw / "Training.csv")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
    monkeypatch.setattr(config, "REGISTRY", tmp_path / "models" / "registry.json")
    monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(config, "CURRENT_VERSION", "dropout-2026.11.0")
    return tmp_path


def test_full_run_writes_every_artifact(env, spark):
    run = steps.run_dir("manual__2026-12-09T10:00:00+00:00")

    steps.ingest_step(run)
    steps.build_step(run, spark=spark)
    version = steps.train_step(run, day="2026-12-09")
    steps.evaluate_step(run)
    decision = steps.promote_step(run)
    report = steps.report_step(run)

    assert version.startswith("dropout-2026.12.09-")
    assert (env / "models" / f"{version}.joblib").exists()
    built = json.loads((run / "build.json").read_text())
    assert built["parity_with_python"] is True
    metrics = json.loads((run / "metrics.json").read_text())
    assert metrics["current_rebuilt"] is True  # no current model file in a fresh folder
    # same data, same seed -> the new model scores exactly like the current one
    assert metrics["new"] == metrics["current"]
    assert decision["verdict"] in {"candidate", "rejected"}
    registry = json.loads((env / "models" / "registry.json").read_text())
    assert registry["entries"][-1]["version"] == version
    assert report.exists() and version in report.read_text(encoding="utf-8")


def test_run_dir_name_is_filesystem_safe(env):
    run = steps.run_dir("manual__2026-12-09T10:00:00+00:00")

    assert ":" not in run.name and "+" not in run.name and run.is_dir()
