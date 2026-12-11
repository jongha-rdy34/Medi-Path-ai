"""build_trainset with PySpark (local mode).

Training.csv -> the same sets as trainset.build_reference.

What Spark does here, stage by stage (rows and seconds are logged for each):
  read_csv        raw one-hot CSV as strings (header row dropped)
  to_symptom_ids  132 one-hot columns -> one sorted array of symptom ids per row
  join_labels     broadcast join Kaggle label -> our disease_id (unknown label = error)
  dedupe          dropDuplicates on (symptoms, disease)
  per_disease     unique combinations per disease (groupBy, for the log and a sanity check)
  seeded_sets     group split, symptom-dropout augmentation, noise and short sets

The seeded step uses one random.Random stream across all rows in a fixed order (that is how
triage.data does it), so it runs as a single ordered Spark partition calling the same functions.
That keeps the result identical to the existing Python build (checked by row counts and hashes),
which is the requirement; the data (4,920 rows) is small, so nothing is lost.

PySpark 4.3 local mode needs Java 17+. API: https://spark.apache.org/docs/4.0.0/api/python/
"""

from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path

from triage.data import load_label_map, load_vocab, symptom_id_from_column

from retrain import config
from retrain.trainset import derive_sets


def spark_session(app: str = "medipath-build-trainset"):
    from pyspark.sql import SparkSession

    # Workers must run the driver's Python (PySpark refuses mixed minor versions).
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    # Workers import retrain/triage when unpickling the seeded-sets function; give them the
    # driver's import path instead of relying on retrain.config having run first.
    paths = [str(config.REPO / "pipeline"), str(config.ML_SERVICE), str(config.DATA_SCRIPTS)]
    current = os.environ.get("PYTHONPATH", "")
    os.environ["PYTHONPATH"] = os.pathsep.join([*paths, *([current] if current else [])])

    return (
        SparkSession.builder.master("local[2]")
        .appName(app)
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "1g"))
        .getOrCreate()
    )


class _Stages(list):
    def run(self, name: str, fn):
        start = time.perf_counter()
        df, rows = fn()
        self.append({"stage": name, "rows": rows, "seconds": round(time.perf_counter() - start, 3)})
        return df


def build_with_spark(
    spark,
    training_csv: Path = config.TRAINING_CSV,
    disease_department_csv: Path = config.DISEASE_DEPARTMENT_CSV,
    symptoms_csv: Path = config.SYMPTOMS_CSV,
    seed: int = config.SEED,
):
    """Returns (sets, stages)."""
    from pyspark.sql import functions as F

    with Path(training_csv).open(encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    label_col = header.index("prognosis")
    columns = [(i, symptom_id_from_column(h)) for i, h in enumerate(header) if h and i != label_col]
    stages = _Stages()

    def read():
        df = spark.read.option("header", "false").csv(str(training_csv))
        df = df.filter(F.col(f"_c{label_col}") != "prognosis").cache()
        return df, df.count()

    raw = stages.run("read_csv", read)

    def to_ids():
        flags = F.array(*[F.when(F.trim(F.col(f"_c{i}")) == "1", F.lit(sid)) for i, sid in columns])
        df = raw.select(
            F.array_sort(F.array_distinct(F.filter(flags, lambda x: x.isNotNull()))).alias(
                "symptoms"
            ),
            F.trim(F.col(f"_c{label_col}")).alias("kaggle_label"),
        ).cache()
        return df, df.count()

    ids = stages.run("to_symptom_ids", to_ids)

    def join():
        labels = spark.createDataFrame(
            sorted(load_label_map(disease_department_csv).items()), ["kaggle_label", "disease"]
        )
        df = ids.join(F.broadcast(labels), "kaggle_label", "left").cache()
        unknown = [
            r.kaggle_label
            for r in df.filter(F.col("disease").isNull())
            .select("kaggle_label")
            .distinct()
            .collect()
        ]
        if unknown:
            raise ValueError(f"labels not in disease_department.csv: {sorted(unknown)}")
        return df.select("symptoms", "disease"), df.count()

    labeled = stages.run("join_labels", join)

    def dedupe():
        df = labeled.dropDuplicates(["symptoms", "disease"]).cache()
        return df, df.count()

    unique = stages.run("dedupe", dedupe)

    def per_disease():
        counts = unique.groupBy("disease").count().collect()
        small = sorted(r.disease for r in counts if r["count"] < 3)
        if small:  # group_split needs a train, a val and a test combination per disease
            raise ValueError(f"diseases with fewer than 3 unique combinations: {small}")
        return None, len(counts)

    stages.run("per_disease", per_disease)

    vocab = load_vocab(symptoms_csv)

    def seeded():
        rows = [(frozenset(r.symptoms), r.disease) for r in unique.collect()]

        def make(partition):
            yield derive_sets(list(partition), vocab, seed)

        (sets,) = spark.sparkContext.parallelize(rows, 1).mapPartitions(make).collect()
        return sets, len(sets["fit"])

    sets = stages.run("seeded_sets", seeded)
    for name in ("train", "val", "test", "noise_test", "short_test"):
        stages.append({"stage": f"  {name}", "rows": len(sets[name]), "seconds": 0.0})
    for df in (raw, ids, unique):
        df.unpersist()
    return sets, list(stages)
