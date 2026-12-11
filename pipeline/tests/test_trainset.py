"""Spark build == pure-Python reference (rows and order-sensitive hashes), plus the on-disk form."""

from retrain import config
from retrain.spark_trainset import build_with_spark
from retrain.trainset import SET_NAMES, build_reference, read_set, summary, write_sets


def test_reference_matches_triage_train_rules(training_csv):
    sets = build_reference(training_csv)

    assert len(sets["test"]) == len(sets["val"]) == 6  # 1 per disease
    split = [{r[0] for r in sets[n]} for n in ("train", "val", "test")]
    assert not (split[0] & split[1] or split[0] & split[2] or split[1] & split[2])
    assert len(sets["fit"]) > len(sets["train"]) + len(sets["val"])  # dropout copies added


def test_spark_build_equals_python_reference(spark, training_csv):
    reference = build_reference(training_csv, seed=42)

    sets, stages = build_with_spark(spark, training_csv, seed=42)

    assert summary(sets) == summary(reference)
    names = [s["stage"] for s in stages]
    assert names[:4] == ["read_csv", "to_symptom_ids", "join_labels", "dedupe"]
    assert all(s["rows"] >= 0 and s["seconds"] >= 0 for s in stages)
    assert stages[0]["rows"] == 54 and stages[3]["rows"] == 36  # 6 x 9 rows -> 6 x 6 unique


def test_spark_build_follows_the_seed(spark, training_csv):
    a, _ = build_with_spark(spark, training_csv, seed=1)
    b, _ = build_with_spark(spark, training_csv, seed=2)

    assert summary(a)["fit"] != summary(b)["fit"]


def test_unknown_label_is_an_error(spark, tmp_path, training_csv):
    bad = tmp_path / "Training.csv"
    bad.write_text(
        training_csv.read_text(encoding="utf-8").replace("Acne", "Not a disease"), encoding="utf-8"
    )

    try:
        build_with_spark(spark, bad, seed=42)
    except ValueError as e:
        assert "Not a disease" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_sets_round_trip_on_disk(tmp_path, training_csv):
    sets = build_reference(training_csv)

    info = write_sets(sets, tmp_path)

    assert set(info) == set(SET_NAMES)
    assert all(read_set(tmp_path, n) == sets[n] for n in SET_NAMES)


def test_pinned_kaggle_hash_is_the_manifest_value():
    assert len(config.TRAINING_CSV_SHA256) == 64
