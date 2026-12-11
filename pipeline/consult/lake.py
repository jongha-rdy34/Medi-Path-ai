"""Date-partitioned Parquet and text files on HDFS (or file:// in tests), through Spark's own
Hadoop client: no extra HDFS library. Layout: <lake>/<table>/dt=YYYY-MM-DD/

PySpark 4.3.0 ships the Hadoop 3.5.0 client, the same version as the apache/hadoop:3.5.0 image.
"""

from __future__ import annotations

from datetime import date, timedelta

from consult import aggregate

SCHEMAS = {
    "consult": (aggregate.CONSULT_SCHEMA, aggregate.normalize_consult),
    "feedback": (aggregate.FEEDBACK_SCHEMA, aggregate.normalize_feedback),
    "opinions": ("consult_id long, opinion_masked string, type string, source string", None),
    "review": ("consult_id long, symptom_id string, matched string, text_masked string", None),
    "confirmed_labels": (
        "consult_id long, symptom_ids array<string>, department_code string, "
        "label_kind string, rating int, source string",
        None,
    ),
}


def _fs(spark, path: str):
    jvm = spark._jvm
    p = jvm.org.apache.hadoop.fs.Path(path)
    return p.getFileSystem(spark._jsc.hadoopConfiguration()), p


def partition_path(base: str, table: str, day: date) -> str:
    return f"{base.rstrip('/')}/{table}/dt={day.isoformat()}"


def write_rows(spark, base: str, table: str, day: date, rows: list[dict]) -> int:
    """Overwrite one day's partition (a rerun replaces it). No rows: nothing is written."""
    if not rows:
        return 0
    schema, normalize = SCHEMAS.get(table, (None, None))
    data = [normalize(r) for r in rows] if normalize else rows
    df = spark.createDataFrame(data, schema) if schema else spark.createDataFrame(data)
    df.coalesce(1).write.mode("overwrite").parquet(partition_path(base, table, day))
    return len(rows)


def write_text(spark, path: str, text: str) -> None:
    fs, p = _fs(spark, path)
    out = fs.create(p, True)
    try:
        out.write(bytearray(text.encode("utf-8")))
    finally:
        out.close()


def partitions(spark, base: str, table: str) -> list[str]:
    fs, p = _fs(spark, f"{base.rstrip('/')}/{table}")
    if not fs.exists(p):
        return []
    names = [s.getPath().getName() for s in fs.listStatus(p) if s.isDirectory()]
    return sorted(n[3:] for n in names if n.startswith("dt="))


def drop_older(spark, base: str, table: str, keep_days: int, today: date) -> list[str]:
    cutoff = today - timedelta(days=keep_days)
    removed = []
    for d in partitions(spark, base, table):
        if date.fromisoformat(d) < cutoff:
            fs, p = _fs(spark, partition_path(base, table, date.fromisoformat(d)))
            fs.delete(p, True)
            removed.append(d)
    return removed
