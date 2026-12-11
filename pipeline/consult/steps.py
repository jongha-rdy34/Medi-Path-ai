"""The three tasks of daily_consult_report. Intermediate data lives only in the lake (HDFS),
never in a local file.

  store(day)  : Postgres -> lake consult/feedback/opinions/confirmed_labels/review (dt=day)
  report(day) : lake (dt=day) -> Spark aggregates -> reports/dt=day/report.md (+ stats.json)
  purge()     : Postgres retention (same rule as purge_consult_data) + old lake partitions
"""

from __future__ import annotations

import json
from datetime import date

from consult import aggregate, config, extract, lake
from consult import report as report_md


def spark_session(app: str = "medipath-consult-report"):
    """Spark local mode, like the retrain DAG, without importing the model code."""
    import os
    import sys

    from pyspark.sql import SparkSession

    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    return (
        SparkSession.builder.master("local[2]")
        .appName(app)
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "1g"))
        .getOrCreate()
    )


def _with(spark, conn):
    own_spark, own_conn = spark is None, conn is None
    return (spark or spark_session(), own_spark), (conn or extract.connect(), own_conn)


def confirmed_labels(feedback: list[dict]) -> list[dict]:
    """Only what a person confirmed (2026-12-11): a helpful result (4-5) or the department they
    actually visited. Never the model's own guess alone; opinions are never labels."""
    out = []
    for f in feedback:
        ids = sorted({s["symptom_id"] for s in f.get("symptoms") or []})
        if not ids:
            continue
        base = {
            "consult_id": f["consult_id"],
            "symptom_ids": ids,
            "rating": int(f["rating"]),
            "source": f.get("source"),
        }
        if f.get("visited_department_code"):
            out.append(
                base | {"department_code": f["visited_department_code"], "label_kind": "visited"}
            )
        elif int(f["rating"]) >= aggregate.HELPFUL_MIN:
            out.append(
                base | {"department_code": f.get("department_code"), "label_kind": "helpful"}
            )
    return out


def store(day: date, spark=None, conn=None, base: str | None = None) -> dict:
    base = base or config.LAKE
    (spark, own_spark), (conn, own_conn) = _with(spark, conn)
    try:
        data = extract.fetch(conn, day)
        texts = {r["consult_id"]: r["text_masked"] for r in data["consented"]}
        review = [
            c | {"text_masked": texts[c["consult_id"]]}
            for c in aggregate.missed_candidates(data["consented"], aggregate.load_vocab())
        ]
        opinions = [
            {
                "consult_id": f["consult_id"],
                "opinion_masked": f["opinion_masked"],
                "type": aggregate.opinion_type(f["opinion_masked"]),
                "source": f["source"],
            }
            for f in data["feedback"]
            if f["opinion_masked"].strip()
        ]
        written = {
            "consult": lake.write_rows(spark, base, "consult", day, data["consults"]),
            "feedback": lake.write_rows(spark, base, "feedback", day, data["feedback"]),
            "opinions": lake.write_rows(spark, base, "opinions", day, opinions),
            "confirmed_labels": lake.write_rows(
                spark, base, "confirmed_labels", day, confirmed_labels(data["feedback"])
            ),
            "review": lake.write_rows(spark, base, "review", day, review),
        }
    finally:
        if own_conn:
            conn.close()
        if own_spark:
            spark.stop()
    print(f"[store] {day} {written}")
    return written


def _read(spark, base: str, table: str, day: date) -> list[dict]:
    if day.isoformat() not in lake.partitions(spark, base, table):
        return []
    df = spark.read.parquet(lake.partition_path(base, table, day))
    return [r.asDict(recursive=True) for r in df.collect()]


def report(day: date, spark=None, base: str | None = None) -> str:
    base = base or config.LAKE
    own = spark is None
    spark = spark or spark_session()
    try:
        consults = _read(spark, base, "consult", day)
        feedback = _read(spark, base, "feedback", day)
        opinions = [r["opinion_masked"] for r in _read(spark, base, "opinions", day)]
        review_count = len(_read(spark, base, "review", day))
        stats = aggregate.daily_stats(spark, consults, feedback)
        errors = aggregate.error_analysis(spark, feedback, consults)
        op = aggregate.opinion_stats(opinions)
        md = report_md.render(day, stats, errors, op, review_count)
        folder = f"{base.rstrip('/')}/reports/dt={day.isoformat()}"
        lake.write_text(spark, f"{folder}/report.md", md)
        summary = {"stats": stats, "errors": errors, "opinions": op, "review_count": review_count}
        lake.write_text(
            spark,
            f"{folder}/stats.json",
            json.dumps(summary, ensure_ascii=False, indent=2, default=str),
        )
    finally:
        if own:
            spark.stop()
    print(f"[report] {folder}/report.md consults={stats['total']}")
    return md


def purge(today: date, spark=None, conn=None, base: str | None = None) -> dict:
    base = base or config.LAKE
    (spark, own_spark), (conn, own_conn) = _with(spark, conn)
    try:
        result = {"postgres": extract.purge(conn)}
        result["lake"] = {
            t: lake.drop_older(spark, base, t, keep, today)
            for t, keep in config.LAKE_RETENTION.items()
        }
    finally:
        if own_conn:
            conn.close()
        if own_spark:
            spark.stop()
    print(f"[purge] {result}")
    return result
