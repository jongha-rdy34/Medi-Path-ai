"""ingest: make sure the Kaggle training file is there and is the pinned version (sha256).

Downloads with the existing data/scripts/download.py only when the file is missing.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from retrain import config


class IngestError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_file(path: Path, expected: str) -> dict:
    path = Path(path)
    if not path.is_file():
        raise IngestError(f"missing: {path}")
    actual = sha256(path)
    if actual != expected:
        raise IngestError(f"sha256 mismatch for {path.name}: {actual} != {expected} (pinned)")
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": actual}


def ingest(raw_dir: Path = config.RAW_DIR, download: bool = True) -> dict:
    training = raw_dir / "kaggle_disease_prediction" / "Training.csv"
    downloaded = False
    if not training.is_file() and download:
        from download import DATASETS, download_all  # data/scripts/download.py

        download_all(DATASETS, raw_dir)
        downloaded = True
    info = verify_file(training, config.TRAINING_CSV_SHA256)
    return info | {"downloaded": downloaded}
