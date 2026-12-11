"""store -> report -> purge end to end on a small sample: sqlite instead of Postgres,
file:// instead of HDFS, Spark local."""

from __future__ import annotations

import json
import sqlite3
from datetime import date

import pytest

from consult import lake, steps

SCHEMA = """
create table consult_log (id integer primary key, hour_bucket text, session_hash text,
  symptoms text, top3 text, department_code text, is_emergency bool, llm_model text,
  response_ms int, turns int, region_code text, source text);
create table consult_feedback (id integer primary key, consult_log_id int, rating int,
  visited_department_code text, opinion_masked text, hour_bucket text, source text);
create table consented_text (id integer primary key, consult_log_id int,
  text_masked text, hour_bucket text, expires_at text);
"""


@pytest.fixture
def db(tmp_path):
    conn = sqlite3.connect(tmp_path / "t.db")
    conn.executescript(SCHEMA)
    sym = [{"symptom_id": "cough", "evidence": "기침이 나요"}]
    for i in range(1, 7):  # 2026-12-10 KST, 09:00-14:00
        conn.execute(
            "insert into consult_log values (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                i,
                f"2026-12-10 0{i - 1}:00:00",
                f"h{i}",
                json.dumps(sym, ensure_ascii=False),
                '[{"disease_id": "common_cold", "likelihood": "high"}]',
                "01",
                0,
                "m",
                500 + i,
                1,
                "11680",
                "simulated",
            ),
        )
    conn.execute(
        "insert into consult_log values (99, '2026-05-01 00:00:00', 'old', '[]', "
        "'[]', '01', 0, 'm', 1, 1, '', 'simulated')"
    )
    rows = [
        (1, 1, 5, "", "", "2026-12-10 01:00:00", "simulated"),
        (2, 2, 2, "", "느려요", "2026-12-10 02:00:00", "simulated"),
        (3, 3, 3, "10", "", "2026-12-10 02:00:00", "simulated"),
        (4, 99, 1, "", "", "2026-05-01 00:00:00", "simulated"),
    ]
    conn.executemany("insert into consult_feedback values (?,?,?,?,?,?,?)", rows)
    conn.execute(
        "insert into consented_text values (1, 2, '기침하고 머리가 아프고 [전화번호]', "
        "'2026-12-10 02:00:00', '2027-01-09 02:00:00')"
    )
    conn.execute(
        "insert into consented_text values (2, 2, 'x', '2026-11-01 02:00:00', "
        "'2026-12-01 02:00:00')"
    )
    conn.commit()
    yield conn
    conn.close()


def test_confirmed_labels_only_from_people():
    fb = [
        {
            "consult_id": 1,
            "rating": 5,
            "department_code": "01",
            "visited_department_code": "",
            "symptoms": [{"symptom_id": "b"}, {"symptom_id": "a"}],
            "source": "live",
        },
        {
            "consult_id": 2,
            "rating": 2,
            "department_code": "01",
            "visited_department_code": "10",
            "symptoms": [{"symptom_id": "a"}],
            "source": "live",
        },
        {
            "consult_id": 3,
            "rating": 3,
            "department_code": "01",
            "visited_department_code": "",
            "symptoms": [{"symptom_id": "a"}],
            "source": "live",
        },
        {
            "consult_id": 4,
            "rating": 1,
            "department_code": "01",
            "visited_department_code": "",
            "symptoms": [{"symptom_id": "a"}],
            "source": "live",
        },
    ]

    got = steps.confirmed_labels(fb)

    assert [(g["consult_id"], g["label_kind"], g["department_code"]) for g in got] == [
        (1, "helpful", "01"),
        (2, "visited", "10"),
    ]
    assert got[0]["symptom_ids"] == ["a", "b"]


def test_store_then_report(spark, db, tmp_path):
    base = f"file://{tmp_path}/lake"

    written = steps.store(date(2026, 12, 10), spark=spark, conn=db, base=base)
    md = steps.report(date(2026, 12, 10), spark=spark, base=base)

    assert written == {
        "consult": 6,
        "feedback": 3,
        "opinions": 1,
        "confirmed_labels": 2,
        "review": 1,
    }
    review = spark.read.parquet(f"{base}/review/dt=2026-12-10").first()
    assert review["symptom_id"] == "headache" and "[전화번호]" in review["text_masked"]
    assert "| 상담 수 | 6 (simulated 6) |" in md
    assert (tmp_path / "lake/reports/dt=2026-12-10/report.md").exists()
    stats = json.loads((tmp_path / "lake/reports/dt=2026-12-10/stats.json").read_text("utf-8"))
    assert stats["stats"]["feedback"]["count"] == 3
    # nothing else on disk: the lake is the only output
    assert sorted(p.name for p in (tmp_path / "lake").iterdir()) == [
        "confirmed_labels",
        "consult",
        "feedback",
        "opinions",
        "reports",
        "review",
    ]


def test_purge_postgres_rule_and_lake(spark, db, tmp_path):
    base = f"file://{tmp_path}/lake"
    lake.write_rows(spark, base, "review", date(2026, 11, 1), [{"consult_id": 1}])
    lake.write_rows(spark, base, "review", date(2026, 12, 10), [{"consult_id": 1}])

    result = steps.purge(date(2026, 12, 11), spark=spark, conn=db, base=base)

    assert db.execute("select id from consented_text").fetchall() in ([(1,)], [])
    assert db.execute("select count(*) from consult_log where id = 99").fetchone() == (0,)
    assert db.execute(
        "select count(*) from consult_feedback where consult_log_id = 99"
    ).fetchone() == (0,)
    assert db.execute("select count(*) from consult_log").fetchone() == (6,)
    assert result["lake"]["review"] == ["2026-11-01"]
