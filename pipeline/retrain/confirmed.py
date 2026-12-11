"""Optional input of retrain_triage (D, 2026-12-11): confirmed feedback from HDFS.

`confirmed_labels` rows come from daily_consult_report: symptom ids plus a department a person
confirmed (a 4-5 point result, or the department they actually visited). Never the model's own
guess alone, never app opinions.

They carry a department, not a disease, so they cannot be training rows for the disease model.
They are a reference metric instead: how often the top-1 disease's department matches the
confirmed one, for the new and the current model. Not part of the promotion rule.

Settings (environment):
  CONFIRMED_LABELS             lake path, e.g. hdfs://namenode:8020/medipath/confirmed_labels
                               (unset: off)
  CONFIRMED_MIN_SAMPLES        minimum rows before the metric is computed (default 200)
  CONFIRMED_INCLUDE_SIMULATED  "true" to count source=simulated rows (demo only; default false)
"""

from __future__ import annotations

import csv
import os

from retrain import config

DEFAULT_MIN_SAMPLES = 200


def min_samples() -> int:
    return int(os.environ.get("CONFIRMED_MIN_SAMPLES") or DEFAULT_MIN_SAMPLES)


def include_simulated() -> bool:
    return os.environ.get("CONFIRMED_INCLUDE_SIMULATED", "").lower() == "true"


def departments_by_disease(path=config.DISEASE_DEPARTMENT_CSV) -> dict[str, tuple[str, tuple]]:
    with open(path, encoding="utf-8") as f:
        return {
            r["disease_id"]: (
                r["department_code"],
                tuple(c for c in (r["alt_department_codes"] or "").split("|") if c),
            )
            for r in csv.DictReader(f)
        }


def load_rows(spark) -> list[dict] | None:
    """Every partition under CONFIRMED_LABELS, or None when the input is off / not there yet."""
    path = os.environ.get("CONFIRMED_LABELS")
    if not path:
        return None
    jvm = spark._jvm
    p = jvm.org.apache.hadoop.fs.Path(path)
    fs = p.getFileSystem(spark._jsc.hadoopConfiguration())
    if not fs.exists(p):
        return []
    # The retention purge can leave the folder with no dt= partition; the glob would then fail.
    names = [s.getPath().getName() for s in fs.listStatus(p) if s.isDirectory()]
    if not any(n.startswith("dt=") for n in names):
        return []
    df = spark.read.option("basePath", path).parquet(f"{path}/dt=*")
    return [r.asDict(recursive=True) for r in df.collect()]


def department_agreement(model, rows: list[dict], dept_of: dict) -> dict:
    hits = 0
    for r in rows:
        top = model.predict(list(r["symptom_ids"]), top_k=1)[0]
        main, alt = dept_of.get(top[0][0], ("", ())) if top else ("", ())
        hits += r["department_code"] in (main, *alt)
    return {"rows": len(rows), "top1": round(hits / len(rows), 4) if rows else 0.0}


def evaluate(
    new, current, rows: list[dict], dept_of: dict, *, min_samples: int, include_simulated: bool
) -> dict:
    usable = [r for r in rows if include_simulated or r.get("source") != "simulated"]
    out = {"rows": len(usable), "min_samples": min_samples}
    if len(usable) < min_samples:
        return out | {
            "used": False,
            "reason": f"확인된 피드백 {len(usable)}건 < 최소 {min_samples}건",
        }
    return out | {
        "used": True,
        "new": department_agreement(new, usable, dept_of),
        "current": department_agreement(current, usable, dept_of),
    }
