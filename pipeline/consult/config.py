"""Settings for the daily consult batch (T54). Every value can be overridden by environment."""

from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(os.environ.get("MEDIPATH_REPO", Path(__file__).resolve().parents[2]))
MAPPINGS = REPO / "data" / "mappings"
# Red-flag rules, read again on stored symptom ids for the emergency breakdown (v1.1.0).
RED_FLAGS = REPO / "ml-service" / "safety" / "red_flags.yaml"
OUT_DIR = Path(os.environ.get("PIPELINE_OUT", REPO / "pipeline" / "out")) / "consult"

KST = ZoneInfo("Asia/Seoul")

# Where the Parquet partitions and reports go. Server: hdfs://namenode:8020/medipath
LAKE = os.environ.get("CONSULT_LAKE", (OUT_DIR / "lake").resolve().as_uri())

# District counts under this are shown as "<5" (2026-12-11 decision).
MIN_REGION_COUNT = int(os.environ.get("CONSULT_MIN_REGION_COUNT", "5"))

# Retention (approved 2026-12-11). Postgres: the same rule as the Django command
# purge_consult_data. HDFS: the same number of days per table.
LOG_RETENTION_DAYS = int(os.environ.get("CONSULT_RETENTION_DAYS", "180"))
CONSENTED_RETENTION_DAYS = 30
LAKE_RETENTION = {
    "consult": LOG_RETENTION_DAYS,
    "feedback": LOG_RETENTION_DAYS,
    "opinions": LOG_RETENTION_DAYS,
    "confirmed_labels": LOG_RETENTION_DAYS,
    "reports": LOG_RETENTION_DAYS,
    "review": CONSENTED_RETENTION_DAYS,  # built from consented text: never kept longer than it
}


def db_params() -> dict:
    """Same POSTGRES_* variables as the backend (.env)."""
    return {
        "host": os.environ.get("POSTGRES_HOST", "postgres"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "dbname": os.environ.get("POSTGRES_DB", "symptom_care"),
        "user": os.environ.get("POSTGRES_USER", "symptom_care"),
        "password": os.environ.get("POSTGRES_PASSWORD", ""),
    }
