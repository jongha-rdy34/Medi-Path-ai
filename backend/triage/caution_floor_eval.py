"""Caution floor on real screens (review 2026-12-30). No DB, no LLM, no ml-service call.

ml-service's `python -m triage.caution_eval --production` writes the model output for symptom
combinations (emergencies already left out by the rules) and runs this module on it:

    python -m triage.caution_floor_eval combos.json --floors 0.05 0.1 0.2   # prints JSON

Each combination goes through the same code as a result screen: plausible(), screen_candidates()
(hide_low, sensitive and rare handling, drop_negligible) and caution_notice() with
CAUTION_MIN_PROB set to each floor.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter


def rates(combos: list[dict], floors) -> list[dict]:
    from django.conf import settings

    from triage import service

    saved = settings.CAUTION_MIN_PROB
    out = []
    try:
        for floor in floors:
            settings.CAUTION_MIN_PROB = floor
            levels: Counter = Counter()
            diseases: Counter = Counter()
            for combo in combos:
                ids = combo["ids"]
                symptoms = [{"symptom_id": i} for i in ids]
                ranked = service.plausible([tuple(r) for r in combo["ranked"]], symptoms)
                visible, _ = service.screen_candidates(ranked, combo.get("supporting", {}), ids)
                notice = service.caution_notice(visible, ids)
                levels[notice["level"] if notice else "off"] += 1
                if notice:
                    diseases.update(r["disease_id"] for r in notice["reasons"])
            out.append({"floor": floor, "answers": len(combos), "urgent": levels["urgent"],
                        "soon": levels["soon"], "diseases": dict(diseases.most_common())})  # fmt: skip
    finally:
        settings.CAUTION_MIN_PROB = saved
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage.caution_floor_eval")
    parser.add_argument("combos", type=argparse.FileType(encoding="utf-8"))
    parser.add_argument("--floors", type=float, nargs="+", default=[0.05, 0.1, 0.2])
    args = parser.parse_args(argv)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    json.dump(rates(json.load(args.combos), args.floors), sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
