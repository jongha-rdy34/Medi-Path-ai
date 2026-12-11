"""MediPath daily consult report (T54), every day 01:00 Asia/Seoul, for the previous KST day:
store (Postgres -> HDFS Parquet, dt=day) -> report (Spark aggregates -> report.md), and
purge (retention: Postgres 180 days / consented text 30 days, and old HDFS partitions).

Manual run for another day: trigger with conf {"day": "2026-12-10"}.
Each task only calls pipeline/consult/steps.py (also: python -m consult run --date ...).

Airflow 3.4 TaskFlow API and time zones, source docs at tag 3.4.0:
https://github.com/apache/airflow/tree/3.4.0/airflow-core/docs
(core-concepts/dags.rst, taskflow.rst, authoring-and-scheduling/timezone.rst)
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pendulum
from airflow.sdk import dag, get_current_context, task

PIPELINE = Path(__file__).resolve().parents[2]  # .../pipeline
if str(PIPELINE) not in sys.path:
    sys.path.insert(0, str(PIPELINE))

KST = "Asia/Seoul"


def target_day() -> date:
    ctx = get_current_context()
    conf = (ctx.get("dag_run") and ctx["dag_run"].conf) or {}
    if conf.get("day"):
        return date.fromisoformat(conf["day"])
    run_at = ctx.get("logical_date") or ctx.get("run_after") or pendulum.now(KST)
    return pendulum.instance(run_at).in_timezone(KST).date() - timedelta(days=1)


@dag(
    dag_id="daily_consult_report",
    description="consult_log -> Spark daily aggregates -> HDFS Parquet (dt) -> markdown report",
    schedule="0 1 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz=KST),  # cron is read in this time zone
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=10)},
    tags=["medipath", "T54"],
    doc_md=__doc__,
)
def daily_consult_report():
    @task
    def store() -> dict:
        from consult import steps

        return steps.store(target_day())

    @task
    def report() -> str:
        from consult import steps

        day = target_day()
        steps.report(day)
        return day.isoformat()

    @task
    def purge() -> dict:
        from consult import steps

        return steps.purge(pendulum.now(KST).date())

    store() >> report() >> purge()


daily_consult_report()
