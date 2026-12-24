"""v1.2 E3 evaluation: department from saved extractions with a model, mixes with E1 (no LLM)."""

import pytest

from triage import v12_eval

CASES = [
    {"id": "A", "field": "f", "text": "-", "primary": "13", "allowed": [], "emergency": False},
    {"id": "B", "field": "f", "text": "-", "primary": "49", "allowed": [], "emergency": False},
    {"id": "C", "field": "f", "text": "-", "primary": "24", "allowed": ["10"], "emergency": True},
]


class FakeModel:
    def __init__(self, table):
        self.table = table
        self.estimator = type(
            "E", (), {"classes_": list({d for v in table.values() for d, _ in v})}
        )

    def predict(self, symptom_ids, top_k):
        return self.table.get(frozenset(symptom_ids), [])[:top_k], []


def g3(cid, rep, symptoms, suspected=False):
    return {
        "case_id": cid,
        "rep": rep,
        "response": {
            "symptoms": [{"symptom_id": s} for s in symptoms],
            "emergency_suspected": suspected,
        },
    }


def test_department_answer_uses_rules_or_llm_and_the_no_symptom_default():
    model = FakeModel({frozenset({"ear_pain"}): [("otitis", 0.6), ("tooth", 0.4)]})
    dept = {"otitis": "13", "tooth": "49"}
    ok = v12_eval.answer(g3("A", 1, ["ear_pain"]), model, dept)
    assert ok == {"primary": "13", "emergency": False, "confidence": pytest.approx(0.6),
                  "symptom_count": 1}  # fmt: skip
    none = v12_eval.answer(g3("B", 1, []), model, dept)
    assert none["primary"] == "23" and none["confidence"] is None
    # LLM suspicion alone counts (rules OR LLM), and an emergency goes to 24
    llm = v12_eval.answer(g3("A", 1, ["ear_pain"], suspected=True), model, dept)
    assert (llm["primary"], llm["emergency"]) == ("24", True)
    rule = v12_eval.answer(g3("C", 1, ["spotting_or_bleeding_during_pregnancy"]), model, dept)
    assert (rule["primary"], rule["emergency"]) == ("24", True)


def test_mix_table_pairs_repeats_with_e1():
    model = FakeModel({frozenset({"ear_pain"}): [("otitis", 0.9)]})
    dept = {"otitis": "13"}
    rows = [g3("A", r, ["ear_pain"]) for r in (1, 2, 3)] + [g3("B", r, []) for r in (1, 2, 3)]
    e1 = {
        "A": [{"primary": "01", "emergency": False}] * 3,
        "B": [{"primary": "49", "emergency": False}] * 3,
    }
    table = {m["id"]: m for m in v12_eval.mix_table(CASES, v12_eval.answers(rows, model, dept), e1)}
    assert table["model"]["majority"]["strict"] == pytest.approx(0.5)  # A right, B -> 23
    assert table["model_or_e1_if_no_symptoms"]["majority"]["strict"] == pytest.approx(1.0)
    assert table["model_or_e1_if_no_symptoms"]["llm_share"] == pytest.approx(0.5)
    assert table["model"]["cases"] == 2
