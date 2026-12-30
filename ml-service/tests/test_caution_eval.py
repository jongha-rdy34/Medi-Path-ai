"""v1.2 caution floor table: how often urgent/soon turn on and how often for an unrelated department."""

from tests.test_v12_eval import CASES, FakeModel, g3
from triage import caution_eval

TABLE = {
    "aaa": {"level": "urgent", "department": "07", "condition": frozenset()},
    "flu": {"level": "soon", "department": "13", "condition": frozenset()},
    "allergy": {"level": "soon", "department": "13", "condition": frozenset({"breathlessness"})},
}


def test_rates_split_urgent_and_soon_and_flag_unrelated_departments():
    model = FakeModel({
        frozenset({"ear_pain"}): [("flu", 0.5), ("aaa", 0.08), ("x", 0.02)],
        frozenset({"tooth"}): [("allergy", 0.6), ("x", 0.4)],
    })  # fmt: skip
    rows = [
        g3("A", 1, ["ear_pain"]),
        g3("B", 1, ["tooth"]),
        g3("C", 1, ["ear_pain"], suspected=True),
    ]
    out = {
        (r["floor"], r["level"]): r
        for r in caution_eval.rates(CASES, rows, model, TABLE, (0.05, 0.1))
    }
    # A (answer 13): soon flu on, urgent aaa (07, unrelated) on at 0.05 only. C is an emergency.
    assert out[(0.05, "urgent")]["on"] == 1 and out[(0.05, "urgent")]["unrelated"] == 1
    assert out[(0.05, "soon")]["on"] == 0  # urgent shown instead
    assert out[(0.1, "urgent")]["on"] == 0
    assert out[(0.1, "soon")]["on"] == 1 and out[(0.1, "soon")]["unrelated"] == 0
    # B: allergy needs breathlessness, absent
    assert out[(0.05, "any")]["on"] == 1 and out[(0.05, "any")]["answers"] == 3
    assert out[(0.05, "any")]["emergency_answers"] == 1


def test_render_has_one_row_per_floor_and_level():
    rows = [{"floor": 0.1, "level": lv, "answers": 10, "emergency_answers": 0, "on": 2,
             "unrelated": 1} for lv in ("urgent", "soon", "any")]  # fmt: skip
    text = caution_eval.render({"k30": rows})
    assert text.count("| 0.1 |") == 3 and "20.0%" in text


class SupportModel(FakeModel):
    vocab = ("breathlessness", "runny_nose", "sweating", "chest_pain")

    def supporting(self, ids, disease):
        return [i for i in ids if i != "runny_nose"]


def test_production_inputs_leave_out_rule_emergencies_and_keep_supporting():
    model = SupportModel({
        frozenset({"breathlessness", "runny_nose"}): [("bronchial_asthma", 0.2)],
        frozenset({"breathlessness", "sweating"}): [("heart_attack", 0.7)],
    })  # fmt: skip
    combos = caution_eval.anchor_combos(list(model.vocab), "breathlessness", 1)
    assert combos == [["breathlessness", "runny_nose"], ["breathlessness", "sweating"],
                      ["breathlessness", "chest_pain"]]  # fmt: skip
    inputs, emergencies = caution_eval.production_inputs(model, combos)
    assert emergencies == 1  # chest_pain alone is an emergency rule
    assert [c["ids"] for c in inputs] == combos[:2]
    assert inputs[1]["ranked"] == [["heart_attack", 0.7]]
    assert inputs[1]["supporting"] == {"heart_attack": ["breathlessness", "sweating"]}
    assert len(caution_eval.anchor_combos(list(model.vocab), "breathlessness", 2)) == 3


def test_render_production_shows_urgent_share_per_floor():
    results = {"호흡곤란 + 1개": {"combos": 3, "emergencies": 1, "rows": [
        {"floor": 0.05, "answers": 2, "urgent": 2, "soon": 0, "diseases": {"heart_attack": 2}},
        {"floor": 0.2, "answers": 2, "urgent": 1, "soon": 0, "diseases": {"heart_attack": 1}},
    ]}}  # fmt: skip
    text = caution_eval.render_production(results)
    assert "| 0.05 | 2 / 2 (100.0%) |" in text and "| 0.2 | 1 / 2 (50.0%) |" in text
    assert "heart_attack 1" in text
