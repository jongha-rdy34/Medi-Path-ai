"""promote (conditional): decide whether the new model is a promotion *candidate* and record it.

Never switches the running service. A person changes MODEL_VERSION (docs/pipeline.md).
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from retrain.config import PromotionRule


def decide(new: dict, current: dict, rule: PromotionRule) -> tuple[str, list[str]]:
    reasons = []
    for name in rule.sets:
        n, c = new[name][rule.metric], current[name][rule.metric]
        if n < c - rule.tolerance:
            reasons.append(f"{name} {rule.metric} {n:.4f} < current {c:.4f}")
    short = new["short_test"][rule.metric]
    if short < rule.min_short:
        reasons.append(f"short_test {rule.metric} {short:.4f} < {rule.min_short}")
    return ("rejected" if reasons else "candidate"), reasons


def record(registry: Path, entry: dict) -> dict:
    """Append to models/registry.json (written atomically)."""
    registry = Path(registry)
    data = (
        json.loads(registry.read_text(encoding="utf-8")) if registry.is_file() else {"entries": []}
    )
    entry = entry | {"recorded_at": datetime.now(UTC).isoformat(timespec="seconds")}
    data["entries"].append(entry)
    registry.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=registry.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, registry)
    return entry
