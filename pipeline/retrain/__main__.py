"""CLI for the retrain pipeline, without Airflow (from pipeline/):

python -m retrain all                      # every step, new run id
python -m retrain build --run-id abc123    # one step of an existing run
"""

from __future__ import annotations

import argparse
import uuid

from retrain import steps

ORDER = ("ingest", "build", "train", "evaluate", "promote", "report")


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m retrain", description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=(*ORDER, "all"))
    ap.add_argument("--run-id", default=None, help="default: a new random hex id")
    ap.add_argument("--day", default=None, help="YYYY-MM-DD for the version name (default today)")
    ap.add_argument("--no-download", action="store_true", help="fail instead of downloading")
    args = ap.parse_args()

    run = steps.run_dir(args.run_id or uuid.uuid4().hex)
    todo = ORDER if args.step == "all" else (args.step,)
    for step in todo:
        print(f"== {step} ({run})")
        if step == "ingest":
            print(steps.ingest_step(run, download=not args.no_download))
        elif step == "build":
            steps.build_step(run)
        elif step == "train":
            print("version:", steps.train_step(run, args.day))
        elif step == "evaluate":
            print(steps.evaluate_step(run))
        elif step == "promote":
            d = steps.promote_step(run)
            print("verdict:", d["verdict"], d["reasons"])
        else:
            print("report:", steps.report_step(run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
