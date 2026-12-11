"""python -m consult {store,report,purge,run} [--date YYYY-MM-DD]   (default: yesterday, KST)"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta

from consult import config, steps


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="consult")
    p.add_argument("step", choices=["store", "report", "purge", "run"])
    p.add_argument("--date", help="KST day to process (default: yesterday)")
    a = p.parse_args(argv)
    today = datetime.now(config.KST).date()
    day = datetime.strptime(a.date, "%Y-%m-%d").date() if a.date else today - timedelta(days=1)
    spark = steps.spark_session()
    try:
        if a.step in ("store", "run"):
            steps.store(day, spark=spark)
        if a.step in ("report", "run"):
            print(steps.report(day, spark=spark))
        if a.step in ("purge", "run"):
            steps.purge(today, spark=spark)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
