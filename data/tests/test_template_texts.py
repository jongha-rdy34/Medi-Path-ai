"""T50 fallback: Kaggle symptom combinations -> template Korean sentences (same schema as AI Hub)."""

import random

from build_template_texts import TEMPLATES, build_examples, render

NAMES = {"itching": ["가려움", "간지러움"], "skin_rash": ["피부 발진"], "cough": ["기침"]}


def test_render_uses_korean_names_and_never_symptom_ids():
    text = render(["itching", "skin_rash"], NAMES, random.Random(0))

    assert "itching" not in text and "skin_rash" not in text
    assert ("가려움" in text or "간지러움" in text) and "피부 발진" in text


def test_build_examples_labels_by_department_and_keeps_schema():
    rows = [(frozenset({"itching", "skin_rash", "cough"}), "fungal_infection")] * 3
    departments = {"fungal_infection": "14"}

    examples = build_examples(rows, departments, NAMES, seed=1, per_row=2)

    assert len(examples) == 6
    assert {e["label"] for e in examples} == {"14"}
    assert {e["disease"] for e in examples} == {"fungal_infection"}
    assert set(examples[0]) == {"text", "label", "labels", "disease"}


def test_build_examples_is_deterministic_and_skips_unknown_diseases():
    rows = [(frozenset({"itching", "cough"}), "fungal_infection"), (frozenset({"cough"}), "x")]

    a = build_examples(rows, {"fungal_infection": "14"}, NAMES, seed=3, per_row=3)
    b = build_examples(rows, {"fungal_infection": "14"}, NAMES, seed=3, per_row=3)

    assert a == b and len(a) == 3


def test_templates_take_one_slot():
    assert all(t.count("{}") == 1 for t in TEMPLATES)
