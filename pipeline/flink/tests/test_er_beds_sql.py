"""Shape of pipeline/flink/er_beds.sql against the producer and the Django table (no PyFlink).
The transform itself runs in test_er_beds_sql_run.py."""

from __future__ import annotations

import re
from pathlib import Path

from kafka.er_producer import BEDS_FIELDS, LIST_FIELDS

SQL = (Path(__file__).parents[1] / "er_beds.sql").read_text(encoding="utf-8")


def statements() -> list[str]:
    no_comments = re.sub(r"--[^\n]*", "", SQL)
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def columns(table: str) -> list[str]:
    ddl = next(s for s in statements() if s.startswith(f"CREATE TABLE {table} "))
    body = ddl[ddl.index("(") + 1 : ddl.index(") WITH")]
    return [ln.split()[0] for ln in body.splitlines() if ln.strip() and "PRIMARY KEY" not in ln]


def test_source_columns_match_what_the_producer_sends():
    meta = ["hpid", "sido", "collected_at"]
    assert columns("er_list") == meta + LIST_FIELDS
    assert columns("er_beds") == meta + BEDS_FIELDS


def test_sink_columns_match_the_django_table():
    model = (Path(__file__).parents[3] / "backend/hospitals/models.py").read_text(encoding="utf-8")
    fields = re.findall(r"^    (\w+) = models\.", model, flags=re.M)
    assert columns("emergency_rooms") == fields


def test_placeholders_are_only_env_names():
    assert set(re.findall(r"\$\{(\w+)\}", SQL)) == {
        "KAFKA_BOOTSTRAP", "JDBC_URL", "POSTGRES_USER", "POSTGRES_PASSWORD",
    }  # fmt: skip


def test_job_script_has_unix_line_endings_in_the_image():
    """Windows checkouts turn run-job.sh into CRLF; bash then fails on `set -o pipefail`."""
    here = Path(__file__).parents[1]
    docker = (here / "Dockerfile").read_text(encoding="utf-8")
    assert "sed -i 's/\\r$//' /opt/flink/usrlib/run-job.sh" in docker
    attrs = (here / ".gitattributes").read_text(encoding="utf-8")
    assert "*.sh text eol=lf" in attrs
