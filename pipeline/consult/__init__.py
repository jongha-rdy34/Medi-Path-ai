"""T54 daily consult batch: Postgres (consult_log, consult_feedback, consented_text)
-> Spark local aggregates -> HDFS Parquet partitions (dt=YYYY-MM-DD) -> markdown report.

Runs the same from the CLI (python -m consult run --date 2026-12-10) and from the Airflow DAG
daily_consult_report. Only masked, already-stored fields are read; nothing here sees raw input.
"""
