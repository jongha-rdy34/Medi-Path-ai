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


def test_main_takes_a_private_case_file_and_run_folders(tmp_path):
    import json

    from triage import train_v12

    model = train_v12.fit(
        [(frozenset({"ear_pain"}), "otitis"), (frozenset({"toothache"}), "tooth")],
        ["ear_pain", "toothache"],
        version="t",
    )
    path = model.save(tmp_path)
    cases = tmp_path / "locked.jsonl"
    cases.write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in CASES[:2]), encoding="utf-8"
    )
    dept = tmp_path / "dept.csv"
    dept.write_text("disease,department_code\notitis,13\ntooth,49\n", encoding="utf-8")

    def folder(name, arm, rows):
        d = tmp_path / name
        d.mkdir()
        (d / "run.json").write_text(json.dumps([{"arm": arm, "version": "v"}]))
        (d / "responses.jsonl").write_text(
            "\n".join(json.dumps({**r, "arm": arm, "status": "ok", "version": "v"}) for r in rows)
        )
        return d

    g3_dir = folder("g3", "e0", [g3("A", 1, ["ear_pain"]), g3("B", 1, ["toothache"])])
    e1 = folder("e1", "e1", [
        {"case_id": c, "rep": 1, "response": {"primary": p, "emergency": False}}
        for c, p in (("A", "13"), ("B", "01"))
    ])  # fmt: skip
    out = tmp_path / "out"
    v12_eval.main([
        "--out", str(out), "--cases", str(cases), "--model", str(path), "--dept", str(dept),
        "--e1-runs", str(e1), "--g1-runs", "none", "--g3-runs", str(g3_dir),
    ])  # fmt: skip
    result = json.loads((out / "e3.json").read_text(encoding="utf-8"))
    assert list(result) == ["E3 g3 (확대 사전, 재학습)"]
    model_only = result["E3 g3 (확대 사전, 재학습)"]["table"][0]
    assert (model_only["id"], model_only["majority"]["strict"]) == ("model", 1.0)
    text = (out / "e3.md").read_text(encoding="utf-8")
    assert "비공개" in text


def test_candidate_a_uses_e1_emergency_only_when_e1_was_called():
    model = FakeModel({frozenset({"ear_pain"}): [("otitis", 0.9)]})
    dept = {"otitis": "13"}
    rows = [g3("A", r, ["ear_pain"]) for r in (1, 2, 3)]
    # E1 says emergency, but confidence 0.9 >= 0.3: E1 is not called, so no emergency
    e1 = {"A": [{"primary": "24", "emergency": True}] * 3}
    table = {m["id"]: m for m in v12_eval.mix_table(CASES, v12_eval.answers(rows, model, dept), e1)}
    a = table["model_or_e1_if_conf_lt_0.3"]
    assert (a["majority"]["strict"], a["llm_share"], a["emergency_over"]) == (1.0, 0.0, 0)
    ref = table["model_or_e1_if_conf_lt_0.3_ref_or_always"]
    assert (ref["majority"]["strict"], ref["emergency_over"]) == (0.0, 1)
    # when E1 is called (no symptom), its emergency counts
    rows = [g3("B", r, []) for r in (1, 2, 3)]
    e1 = {"B": [{"primary": "49", "emergency": True}] * 3}
    table = {m["id"]: m for m in v12_eval.mix_table(CASES, v12_eval.answers(rows, model, dept), e1)}
    assert table["model_or_e1_if_conf_lt_0.3"]["emergency_over"] == 1


def test_coverage_counts_cases_and_repeats_and_warns():
    model = FakeModel({frozenset({"ear_pain"}): [("otitis", 0.9)]})
    rows = [g3("A", r, ["ear_pain"]) for r in (1, 2, 3)] + [g3("B", 1, ["ear_pain"])]
    e1 = {"A": [{"primary": "13", "emergency": False}] * 3,
          "B": [{"primary": "13", "emergency": False}] * 3}  # fmt: skip
    cov = v12_eval.coverage(CASES, v12_eval.answers(rows, model, {"otitis": "13"}), e1, reps=3)
    assert cov == {"cases": 3, "scored": 2, "missing": 1, "short": 1,
                   "model_reps": {"0": 1, "1": 1, "3": 1}, "e1_reps": {"0": 1, "3": 2}}  # fmt: skip
    text = v12_eval.render({"run": {"coverage": cov, "table": []}})
    assert "채점 문장 2 / 3" in text and "경고" in text
    ok = {"cases": 1, "scored": 1, "missing": 0, "short": 0, "model_reps": {"3": 1},
          "e1_reps": {"3": 1}}  # fmt: skip
    assert "경고" not in v12_eval.render({"run": {"coverage": ok, "table": []}})
