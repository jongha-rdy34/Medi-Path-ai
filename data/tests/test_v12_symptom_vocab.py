"""v1.2 expanded symptom dictionary draft: map rules and the committed outputs."""

from __future__ import annotations

import csv
from pathlib import Path

import build_symptom_vocab as vocab

V12 = Path(__file__).resolve().parents[1] / "v12"


def row(col, action, sid="", name="", syn="", note=""):
    return {
        "kaggle_column": col,
        "action": action,
        "symptom_id": sid,
        "name_ko": name,
        "synonyms_ko": syn,
        "note": note,
    }


V11 = [
    {"symptom_id": "headache", "name_ko": "두통", "synonyms_ko": "머리가 아픔"},
    {"symptom_id": "chest_pain", "name_ko": "흉통", "synonyms_ko": "가슴 통증"},
]


def test_a_valid_map_has_no_errors():
    rows = [
        row("headache", "merge", "headache"),
        row("ear pain", "new", "ear_pain", "귀 통증", "귀가 아픔"),
        row("ear ache", "merge", "ear_pain"),
        row("symptoms of eye", "drop"),
    ]
    assert vocab.validate(rows, V11) == []


def test_map_errors_are_reported():
    rows = [
        row("headache", "new", "headache", "두통2"),
        row("x", "merge", "nowhere"),
        row("y", "new", "family_history", "가족력"),
        row("z", "new", "Bad Id", "이름"),
        row("w", "new", "w_pain", "", "가슴 통증"),
        row("x", "drop"),
    ]
    errors = "\n".join(vocab.validate(rows, V11))
    for expected in (
        "new id already in v1.1",
        "merge target unknown: x",
        "risk factor",
        "bad id",
        "without name_ko",
        "'가슴 통증' in both chest_pain and w_pain",
        "column mapped twice: x",
    ):
        assert expected in errors


def test_build_keeps_v11_first_and_lists_merged_columns():
    rows = [
        row("sharp chest pain", "merge", "chest_pain"),
        row("ear pain", "new", "ear_pain", "귀 통증", "귀가 아픔", "note"),
        row("pulling at ears", "merge", "ear_pain"),
    ]
    out = vocab.build_rows(rows, V11)
    assert [r["symptom_id"] for r in out] == ["headache", "chest_pain", "ear_pain"]
    assert out[1]["kaggle_columns"] == "sharp chest pain"
    assert out[1]["source"] == "v1.1"
    assert out[2] | {} == {
        "symptom_id": "ear_pain",
        "name_ko": "귀 통증",
        "synonyms_ko": "귀가 아픔",
        "source": "kaggle773",
        "kaggle_columns": "ear pain|pulling at ears",
        "note": "note",
    }


def test_kept_diseases_counts_unique_combinations(tmp_path):
    raw = tmp_path / "raw.csv"
    lines = ["diseases,a,b,c"]
    lines += ["flu,1,0,0", "flu,1,0,0", "flu,0,1,0", "flu,1,1,0"]  # 3 unique
    lines += ["rare,0,0,1", "rare,0,0,1"]  # 1 unique
    raw.write_text("\n".join(lines) + "\n", encoding="utf-8")
    kept, used = vocab.kept_diseases(raw, min_combos=3)
    assert kept == {"flu": 3}
    assert used == {"a", "b"}


def read(name):
    with (V12 / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_committed_map_is_valid():
    assert vocab.validate(read("kaggle773_symptom_map.csv"), vocab.read_csv(vocab.V11_CSV)) == []


def test_committed_draft_matches_the_map_and_keeps_every_v11_symptom():
    map_rows = read("kaggle773_symptom_map.csv")
    v11 = vocab.read_csv(vocab.V11_CSV)
    draft = read("symptoms_draft.csv")
    assert draft == vocab.build_rows(map_rows, v11, read("extra_symptoms.csv"))
    assert [r["symptom_id"] for r in draft[: len(v11)]] == [r["symptom_id"] for r in v11]


EXTRA = [{"symptom_id": "uncontrolled_bleeding", "name_ko": "지혈이 안 되는 출혈",
          "synonyms_ko": "피가 안 멈춤", "note": "R9"}]  # fmt: skip


def test_manual_extra_symptoms_are_appended_and_validated():
    out = vocab.build_rows([], V11, EXTRA)
    assert out[-1]["symptom_id"] == "uncontrolled_bleeding"
    assert out[-1]["source"] == "manual"
    assert vocab.validate([], V11, EXTRA) == []
    clash = [{**EXTRA[0], "symptom_id": "headache"}]
    assert "already in v1.1" in "\n".join(vocab.validate([], V11, clash))
    term = [{**EXTRA[0], "synonyms_ko": "가슴 통증"}]
    assert "in both chest_pain" in "\n".join(vocab.validate([], V11, term))


def test_committed_draft_has_the_manual_extras():
    extra = read("extra_symptoms.csv")
    assert [r["symptom_id"] for r in extra] == ["uncontrolled_bleeding"]
    draft = read("symptoms_draft.csv")
    assert draft == vocab.build_rows(
        read("kaggle773_symptom_map.csv"), vocab.read_csv(vocab.V11_CSV), extra
    )
