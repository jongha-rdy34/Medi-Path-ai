"""The DAG file imports cleanly (no syntax/import errors or cycles) and has the six steps in order.
Skipped where Airflow is not installed; CI installs it (see .github/workflows/ci.yml)."""

from pathlib import Path

import pytest

pytest.importorskip("airflow")

DAGS = Path(__file__).resolve().parents[1] / "airflow" / "dags"


@pytest.fixture(scope="module")
def dag(tmp_path_factory):
    import os

    os.environ.setdefault("AIRFLOW_HOME", str(tmp_path_factory.mktemp("airflow")))
    from airflow.dag_processing.dagbag import DagBag

    bag = DagBag(dag_folder=str(DAGS))
    assert bag.import_errors == {}, bag.import_errors
    return bag.dags["retrain_triage"]


def test_six_steps_in_order(dag):
    order = ["ingest", "build_trainset", "train", "evaluate", "promote", "report"]

    assert [t.task_id for t in dag.topological_sort()] == order
    for a, b in zip(order, order[1:], strict=False):
        assert dag.get_task(a).downstream_task_ids == {b}


def test_manual_by_default_and_paused(dag):
    assert type(dag.timetable).__name__ == "NullTimetable"
    assert dag.is_paused_upon_creation is True
    assert dag.catchup is False
    assert dag.max_active_runs == 1


def test_weekly_schedule_when_configured(monkeypatch, tmp_path):
    monkeypatch.setenv("RETRAIN_SCHEDULE", "0 3 * * 1")
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    from airflow.dag_processing.dagbag import DagBag

    weekly = DagBag(dag_folder=str(DAGS)).dags["retrain_triage"]
    assert type(weekly.timetable).__name__ == "CronTriggerTimetable"
    assert weekly.timetable.expression == "0 3 * * 1"


@pytest.fixture(scope="module")
def consult_dag(tmp_path_factory):
    import os

    os.environ.setdefault("AIRFLOW_HOME", str(tmp_path_factory.mktemp("airflow")))
    from airflow.dag_processing.dagbag import DagBag

    bag = DagBag(dag_folder=str(DAGS))
    assert bag.import_errors == {}, bag.import_errors
    return bag.dags["daily_consult_report"]


def test_daily_consult_report_shape(consult_dag):
    assert [t.task_id for t in consult_dag.topological_sort()] == ["store", "report", "purge"]
    assert consult_dag.timetable.expression == "0 1 * * *"
    assert str(consult_dag.timezone.name) == "Asia/Seoul"
    assert consult_dag.catchup is False and consult_dag.max_active_runs == 1
