"""MediPath triage model retrain (T53): ingest -> build_trainset (Spark) -> train -> evaluate
-> promote (candidate only, never switches the service) -> report.

Manual by default. The weekly schedule is off unless RETRAIN_SCHEDULE is set (e.g. "0 3 * * 1",
Mondays 03:00 UTC), so unpausing the DAG to run it by hand never starts an extra scheduled run.
Each task only calls
pipeline/retrain/steps.py, which also runs without Airflow (python -m retrain all).

Airflow 3.4 TaskFlow API (airflow.sdk), source docs at tag 3.4.0:
https://github.com/apache/airflow/tree/3.4.0/airflow-core/docs
(core-concepts/dags.rst, taskflow.rst)
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

from airflow.sdk import dag, get_current_context, task

PIPELINE = Path(__file__).resolve().parents[2]  # .../pipeline
if str(PIPELINE) not in sys.path:
    sys.path.insert(0, str(PIPELINE))


def _run():
    from retrain import steps

    ctx = get_current_context()
    return steps, steps.run_dir(ctx["run_id"]), ctx


@dag(
    dag_id="retrain_triage",
    description="Kaggle -> Spark trainset -> train -> evaluate vs current -> promotion candidate",
    schedule=os.environ.get("RETRAIN_SCHEDULE") or None,  # weekly: "0 3 * * 1"
    start_date=datetime(2026, 12, 1),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    tags=["medipath", "T53"],
    doc_md=__doc__,
)
def retrain_triage():
    @task
    def ingest() -> dict:
        steps, run, _ = _run()
        return steps.ingest_step(run)

    @task
    def build_trainset() -> dict:
        steps, run, _ = _run()
        result = steps.build_step(run)
        return {"parity_with_python": result["parity_with_python"], "stages": result["stages"]}

    @task
    def train() -> str:
        steps, run, ctx = _run()
        day = ctx["logical_date"].date().isoformat() if ctx.get("logical_date") else None
        return steps.train_step(run, day)

    @task
    def evaluate() -> dict:
        steps, run, _ = _run()
        m = steps.evaluate_step(run)
        return {"new": m["new"], "current": m["current"], "current_version": m["current_version"]}

    @task
    def promote() -> dict:
        steps, run, _ = _run()
        d = steps.promote_step(run)
        return {"verdict": d["verdict"], "reasons": d["reasons"], "version": d["version"]}

    @task
    def report() -> str:
        steps, run, _ = _run()
        return str(steps.report_step(run))

    ingest() >> build_trainset() >> train() >> evaluate() >> promote() >> report()


retrain_triage()
