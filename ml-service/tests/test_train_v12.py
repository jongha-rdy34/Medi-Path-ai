"""v1.2 E3: retrain on the Kaggle 773 data with the expanded dictionary draft (tiny fake files)."""

import csv
from pathlib import Path

import pytest

from triage import train_v12


def write(path: Path, header: list[str], rows: list[list]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


@pytest.fixture
def files(tmp_path):
    raw = write(
        tmp_path / "raw.csv",
        ["diseases", "sharp chest pain", "cough", "ear pain", "symptoms of eye", "toothache"],
        [
            ["flu", 0, 1, 0, 1, 0],
            ["flu", 1, 1, 0, 0, 0],
            ["otitis media", 0, 0, 1, 0, 0],
            ["otitis media", 0, 1, 1, 0, 0],
            ["rare thing", 0, 0, 0, 0, 1],  # not kept
        ],
    )
    vmap = write(
        tmp_path / "map.csv",
        ["kaggle_column", "action", "symptom_id", "name_ko", "synonyms_ko", "note"],
        [
            ["sharp chest pain", "merge", "chest_pain", "", "", ""],
            ["cough", "merge", "cough", "", "", ""],
            ["ear pain", "new", "ear_pain", "귀 통증", "", ""],
            ["symptoms of eye", "drop", "", "", "", ""],
            ["toothache", "new", "toothache", "치통", "", ""],
        ],
    )
    kept = write(
        tmp_path / "kept.csv", ["disease", "unique_combos"], [["flu", 2], ["otitis media", 2]]
    )
    return raw, vmap, kept


def test_load_maps_columns_drops_dropped_ones_and_keeps_only_kept_diseases(files):
    rows = train_v12.load_773(*files)
    assert sorted((sorted(s), d) for s, d in rows) == [
        (["chest_pain", "cough"], "flu"),
        (["cough"], "flu"),
        (["cough", "ear_pain"], "otitis_media"),
        (["ear_pain"], "otitis_media"),
    ]


def test_split_keeps_every_disease_in_train_and_no_combination_in_both():
    rows = [(frozenset({f"{d}{i}"}), d) for d in ("a", "b") for i in range(20)]
    train, test = train_v12.split(rows, seed=1, test_frac=0.1)
    assert {d for _, d in train} == {"a", "b"}
    assert len(test) == 4 and not {r[0] for r in train} & {r[0] for r in test}
    # a disease with too few combinations is kept for training only
    few = [(frozenset({"x"}), "c"), (frozenset({"y"}), "c")]
    train, test = train_v12.split(few, seed=1, test_frac=0.1)
    assert len(train) == 2 and test == []


def test_cap_limits_rows_per_disease_reproducibly():
    rows = [(frozenset({f"s{i}"}), "a") for i in range(50)] + [(frozenset({"t"}), "b")]
    a = train_v12.cap(rows, 10, seed=3)
    assert sum(d == "a" for _, d in a) == 10 and sum(d == "b" for _, d in a) == 1
    assert a == train_v12.cap(rows, 10, seed=3)


def test_department_sums_disease_probabilities():
    preds = [("flu", 0.4), ("pneumonia", 0.3), ("otitis_media", 0.2)]
    dept = {"flu": "01", "pneumonia": "01", "otitis_media": "13"}
    assert train_v12.department(preds, dept) == ("01", pytest.approx(0.7))
    assert train_v12.department([], dept) == (None, None)


def test_fit_predicts_the_training_disease(files):
    rows = train_v12.load_773(*files)
    vocab = ["chest_pain", "cough", "ear_pain", "toothache", "family_history"]
    model = train_v12.fit(rows, vocab, version="t")
    assert "family_history" not in model.features
    assert model.predict(["ear_pain"], 1)[0][0][0] == "otitis_media"


def test_dept_map_uses_disease_slugs(tmp_path):
    path = write(
        tmp_path / "d.csv",
        ["disease", "name_ko", "kcd3", "department_code", "alt_department_codes", "shares",
         "patients", "flag", "review_status"],
        [["otitis media", "중이염", "H66", "13", "11", "", "1", "", "draft"]],
    )  # fmt: skip
    assert train_v12.load_dept_map(path) == {"otitis_media": "13"}
