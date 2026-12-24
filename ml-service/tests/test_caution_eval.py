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
