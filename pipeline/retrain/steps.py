"""The six pipeline steps. Each reads and writes files in one run folder
(<PIPELINE_OUT>/<run id>/), so they run the same from the CLI, a test, or an Airflow task.

  ingest.json -> trainset/*.jsonl + build.json -> version.txt -> metrics.json
  -> decision.json (+ models/registry.json) -> report.md
"""

from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path

from retrain import config
from retrain.evaluate import evaluate_model, load_current
from retrain.ingest import ingest
from retrain.promote import decide, record
from retrain.report import render
from retrain.train_step import train_model, version_name
from retrain.trainset import build_reference, read_set, summary, write_sets

SETS_FOR_EVAL = ("test", "noise_test", "short_test")


def run_dir(run_id: str) -> Path:
    path = config.OUT_DIR / re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id)
    path.mkdir(parents=True, exist_ok=True)
    (path / "run_id.txt").write_text(run_id, encoding="utf-8")
    return path


def _write(run: Path, name: str, data) -> None:
    (run / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _read(run: Path, name: str):
    return json.loads((run / name).read_text(encoding="utf-8"))


def ingest_step(run: Path, download: bool = True) -> dict:
    info = ingest(config.RAW_DIR, download=download)
    _write(run, "ingest.json", info)
    return info


def build_step(run: Path, spark=None) -> dict:
    """Spark build, then the same sets from the pure-Python build to prove they are identical."""
    from retrain.spark_trainset import build_with_spark, spark_session

    own = spark is None
    spark = spark or spark_session()
    start = time.perf_counter()
    try:
        sets, stages = build_with_spark(spark, config.TRAINING_CSV, seed=config.SEED)
    finally:
        if own:
            spark.stop()
    spark_seconds = round(time.perf_counter() - start, 3)
    info = write_sets(sets, run / "trainset")
    reference = summary(build_reference(config.TRAINING_CSV, seed=config.SEED))
    result = {
        "seed": config.SEED,
        "stages": stages,
        "spark_seconds_total": spark_seconds,
        "sets": info,
        "parity_with_python": info == reference,
    }
    _write(run, "build.json", result)
    if not result["parity_with_python"]:
        raise RuntimeError("Spark sets differ from the Python build (see build.json)")
    for st in stages:
        print(f"[build_trainset] {st['stage']:<16} rows={st['rows']:<6} {st['seconds']}s")
    return result


def train_step(run: Path, day: str | None = None) -> str:
    run_id = (run / "run_id.txt").read_text(encoding="utf-8")
    version = version_name(date.fromisoformat(day) if day else date.today(), run_id)
    train_model(read_set(run / "trainset", "fit"), version, config.MODELS_DIR)
    (run / "version.txt").write_text(version, encoding="utf-8")
    return version


def evaluate_step(run: Path, spark=None) -> dict:
    from triage.model import TriageModel

    sets = {n: read_set(run / "trainset", n) for n in SETS_FOR_EVAL}
    version = (run / "version.txt").read_text(encoding="utf-8")
    new = TriageModel.load(config.MODELS_DIR / f"{version}.joblib")
    current, rebuilt = load_current(config.CURRENT_VERSION, config.MODELS_DIR)
    result = {
        "version": version,
        "current_version": current.version,
        "current_rebuilt": rebuilt,
        "new": evaluate_model(new, sets),
        "current": evaluate_model(current, sets),
    }
    result["confirmed"] = _confirmed(new, current, spark)
    _write(run, "metrics.json", result)
    return result


def _confirmed(new, current, spark=None) -> dict | None:
    """Optional confirmed-feedback metric (retrain/confirmed.py). None when it is off."""
    import os

    from retrain import confirmed

    if not os.environ.get("CONFIRMED_LABELS"):
        return None
    from retrain.spark_trainset import spark_session

    own = spark is None
    spark = spark or spark_session("medipath-confirmed-labels")
    try:
        rows = confirmed.load_rows(spark) or []
    finally:
        if own:
            spark.stop()
    return confirmed.evaluate(
        new,
        current,
        rows,
        confirmed.departments_by_disease(),
        min_samples=confirmed.min_samples(),
        include_simulated=confirmed.include_simulated(),
    )


def promote_step(run: Path, rule: config.PromotionRule | None = None) -> dict:
    rule = rule or config.PromotionRule.from_env()
    m = _read(run, "metrics.json")
    verdict, reasons = decide(m["new"], m["current"], rule)
    entry = record(
        config.REGISTRY,
        {
            "version": m["version"],
            "run_id": (run / "run_id.txt").read_text(encoding="utf-8"),
            "verdict": verdict,
            "reasons": reasons,
            "metrics": m["new"],
            "compared_with": m["current_version"],
            "current_metrics": m["current"],
            "rule": rule.__dict__ | {"sets": list(rule.sets)},
        },
    )
    _write(run, "decision.json", entry)
    return entry


def report_step(run: Path) -> Path:
    m, d, b = _read(run, "metrics.json"), _read(run, "decision.json"), _read(run, "build.json")
    md = render(
        {
            "run_id": d["run_id"],
            "version": m["version"],
            "current_version": m["current_version"],
            "current_rebuilt": m["current_rebuilt"],
            "new": m["new"],
            "current": m["current"],
            "verdict": d["verdict"],
            "reasons": d["reasons"],
            "rule": d["rule"],
            "stages": b["stages"],
            "sets": b["sets"],
            "confirmed": m.get("confirmed"),
        }
    )
    path = run / "report.md"
    path.write_text(md, encoding="utf-8")
    print(md)
    return path
