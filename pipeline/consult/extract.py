"""Read one KST day from Postgres. Selects only the stored, masked columns: never session_hash
(no need), and consented text only together with the symptom ids it was turned into."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, time, timedelta

from consult import config

CONSULT_COLS = (
    "id, hour_bucket, symptoms, top3, department_code, is_emergency, llm_model, response_ms, "
    "turns, region_code, source"
)
CONSULTS = f"select {CONSULT_COLS} from consult_log where hour_bucket >= %s and hour_bucket < %s"
FEEDBACK = (
    "select f.consult_log_id, f.rating, f.visited_department_code, f.opinion_masked, f.source, "
    "c.symptoms, c.department_code, c.top3 from consult_feedback f "
    "join consult_log c on c.id = f.consult_log_id "
    "where f.hour_bucket >= %s and f.hour_bucket < %s order by f.id"
)
CONSENTED = (
    "select t.consult_log_id, t.text_masked, c.symptoms from consented_text t "
    "join consult_log c on c.id = t.consult_log_id "
    "where t.hour_bucket >= %s and t.hour_bucket < %s and t.expires_at > %s order by t.id"
)


def day_window(day: date) -> tuple[datetime, datetime]:
    """[00:00, 24:00) Asia/Seoul as UTC datetimes."""
    start = datetime.combine(day, time(), tzinfo=config.KST).astimezone(UTC)
    return start, start + timedelta(days=1)


def _json(value):
    return json.loads(value) if isinstance(value, str | bytes) else value


def _iso(value) -> str:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat() if value.tzinfo else value.isoformat()
    return str(value)


def _query(conn, sql: str, params: tuple) -> list[tuple]:
    if isinstance(conn, sqlite3.Connection):  # tests; Django's sqlite stores naive UTC text
        sql = sql.replace("%s", "?")
        params = tuple(
            p.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S") if isinstance(p, datetime) else p
            for p in params
        )
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cur.close()


def fetch(conn, day: date, now: datetime | None = None) -> dict[str, list[dict]]:
    start, end = day_window(day)
    names = [c.strip() for c in CONSULT_COLS.split(",")]
    consults = []
    for row in _query(conn, CONSULTS + " order by id", (start, end)):
        r = dict(zip(names, row, strict=True))
        r["hour_bucket"] = _iso(r["hour_bucket"])
        r["symptoms"], r["top3"] = _json(r["symptoms"]), _json(r["top3"])
        r["is_emergency"] = bool(r["is_emergency"])
        consults.append(r)

    feedback = [
        {
            "consult_id": cid,
            "rating": rating,
            "visited_department_code": visited or "",
            "opinion_masked": opinion or "",
            "source": source,
            "symptoms": _json(symptoms),
            "department_code": dept,
            "top3": _json(top3),
        }
        for cid, rating, visited, opinion, source, symptoms, dept, top3 in _query(
            conn, FEEDBACK, (start, end)
        )
    ]

    consented = [
        {
            "consult_id": cid,
            "text_masked": text,
            "symptom_ids": [s["symptom_id"] for s in _json(symptoms)],
        }
        for cid, text, symptoms in _query(conn, CONSENTED, (start, end, now or datetime.now(UTC)))
    ]
    return {"consults": consults, "feedback": feedback, "consented": consented}


def purge(conn, now: datetime | None = None) -> dict[str, int]:
    """Same rule as `manage.py purge_consult_data`: consented text past expires_at, consult logs
    older than LOG_RETENTION_DAYS with their feedback and texts. Django emulates CASCADE in
    Python (the database foreign keys have no ON DELETE), so children are deleted first here."""
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=config.LOG_RETENTION_DAYS)
    old = "select id from consult_log where hour_bucket < %s"
    steps = [
        ("consented_text", "delete from consented_text where expires_at <= %s", (now,)),
        (
            "consented_text_old_logs",
            f"delete from consented_text where consult_log_id in ({old})",
            (cutoff,),
        ),
        (
            "consult_feedback",
            f"delete from consult_feedback where consult_log_id in ({old})",
            (cutoff,),
        ),
        ("consult_log", "delete from consult_log where hour_bucket < %s", (cutoff,)),
    ]
    counts = {}
    for name, sql, params in steps:
        if isinstance(conn, sqlite3.Connection):
            sql = sql.replace("%s", "?")
            params = tuple(p.strftime("%Y-%m-%d %H:%M:%S") for p in params)
        cur = conn.cursor()
        cur.execute(sql, params)
        counts[name] = cur.rowcount
        cur.close()
    conn.commit()
    return counts


def connect():
    import psycopg2  # in the apache/airflow image (postgres provider)

    return psycopg2.connect(**config.db_params())
