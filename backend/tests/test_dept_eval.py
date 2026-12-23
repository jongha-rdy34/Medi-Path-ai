"""v1.2 baseline scoring: E0 answers replayed through the real flow (stub ml-service), metrics."""

import json

import pytest
from django.core.management import CommandError, call_command

from triage import dept_eval

CASES = [
    {"id": "A", "field": "내과", "text": "기침이 나고 가래가 있어요", "primary": "01",
     "allowed": ["23"], "emergency": False},
    {"id": "B", "field": "치과", "text": "잇몸이 부었어요", "primary": "49", "allowed": [],
     "emergency": False},
    {"id": "C", "field": "내과", "text": "가슴이 쥐어짜듯 아파요", "primary": "24",
     "allowed": ["01"], "emergency": True},
]  # fmt: skip


def ans(primary, emergency=False, model="m", alts=(), symptoms=1, latency=1.0):
    return {
        "primary": primary,
        "alternatives": list(alts),
        "emergency": emergency,
        "served_model": model,
        "latency_s": latency,
        "symptom_count": symptoms,
    }


# --- metrics ---------------------------------------------------------------------------------


def test_majority_needs_two_of_three_and_all_different_counts_as_no_answer():
    assert dept_eval.majority(["01", "01", "05"]) == "01"
    assert dept_eval.majority(["01", "05", "23"]) is None
    assert dept_eval.majority(["01", None, None]) is None
    assert dept_eval.majority(["05"]) == "05"  # a one-repeat trial run


@pytest.mark.parametrize(
    ("b", "c", "p"),
    [(0, 0, 1.0), (0, 6, 0.0312), (6, 0, 0.0312), (2, 3, 1.0), (1, 9, 0.0215), (0, 23, 2.38e-7)],
)
def test_exact_mcnemar(b, c, p):
    assert dept_eval.mcnemar(b, c) == pytest.approx(p, rel=1e-3)


def test_arm_metrics():
    answers = {
        "A": [ans("01"), ans("23"), ans("01")],  # strict 2/3, allowed 3/3, majority 01
        "B": [ans("01", symptoms=0), ans("23", symptoms=0), ans("05", symptoms=0)],  # no majority
        "C": [ans("24", True), ans("01", False), ans("24", True, model="fb")],
    }

    m = dept_eval.arm_metrics(CASES, answers, primary_model="m")

    assert m["answers"] == 9
    assert m["accuracy"]["per_answer"] == {"strict": round(4 / 9, 4), "allowed": round(6 / 9, 4)}
    assert m["accuracy"]["majority"] == {"strict": round(2 / 3, 4), "allowed": round(2 / 3, 4)}
    assert m["by_field"]["치과"] == {"n": 1, "allowed": 0.0}
    assert m["by_field"]["내과"] == {"n": 2, "allowed": 1.0}
    assert m["zero_symptom_rate"] == round(3 / 9, 4)
    assert m["emergency"]["missed_answers"] == 1 and m["emergency"]["over_answers"] == 0
    assert m["emergency"]["missed_cases_majority"] == 0
    assert m["consistency"] == 0.0  # no case answered the same three times
    assert m["fallback_answers"] == 1
    assert m["without_fallback"]["cases"] == 2


def test_consistency_counts_cases_answered_the_same_every_time():
    answers = {
        "A": [ans("01")] * 3,
        "B": [ans("49")] * 3,
        "C": [ans("24", True), ans("01"), ans("24", True)],
    }

    assert dept_eval.arm_metrics(CASES, answers, primary_model="m")["consistency"] == round(
        2 / 3, 4
    )


def test_comparison_pairs_majority_answers():
    e0 = {"A": [ans("01")] * 3, "B": [ans("23")] * 3, "C": [ans("24", True)] * 3}
    e1 = {"A": [ans("05")] * 3, "B": [ans("49")] * 3, "C": [ans("24", True)] * 3}

    c = dept_eval.compare(CASES, e0, e1, primary_model="m")

    assert c["allowed"] == {"e0_only": 1, "e1_only": 1, "both": 1, "neither": 0, "p": 1.0}


# --- E0 replay through the real flow (stub ml-service and rules) -----------------------------


def response(*ids, emergency=False):
    return {
        "symptoms": [{"symptom_id": i, "evidence": "x"} for i in ids],
        "answered": [],
        "emergency_suspected": emergency,
        "emergency_reason": "위급" if emergency else None,
    }


def test_replay_asks_nothing_new_and_answers_follow_up_cards_with_dont_know():
    out = dept_eval.replay_e0(CASES[0]["text"], response("cough", "phlegm"))

    # Two symptoms: one round of (fallback) cards answered "잘 모르겠어요", then the result.
    assert out["question_rounds"] == 1
    assert out["primary"] == "01"  # stub: pneumonia first -> 내과
    assert out["emergency"] is False
    assert out["llm_calls"] == 1  # the saved extraction only


def test_replay_emergency_goes_to_the_er_at_once():
    out = dept_eval.replay_e0(CASES[2]["text"], response("chest_pain"))

    assert out["question_rounds"] == 0
    assert (out["primary"], out["emergency"]) == ("24", True)


def test_replay_uses_the_sentence_for_text_rules():
    # No symptom, but the sentence names a tooth/gum problem: the dental rule sends it to 49.
    out = dept_eval.replay_e0(CASES[1]["text"], response())

    assert out["primary"] == "49"
    assert out["symptom_count"] == 0


def test_replay_without_symptoms_ends_like_the_service():
    out = dept_eval.replay_e0("뭔가 이상해요", response())

    assert out["primary"] == "23" and out["question_rounds"] >= 1


@pytest.mark.django_db
def test_replay_writes_nothing_to_the_database():
    from triage.models import ConsultLog, TriageSession

    dept_eval.replay_e0(CASES[0]["text"], response("cough", "phlegm"))

    assert TriageSession.objects.count() == 0 and ConsultLog.objects.count() == 0


# --- command ---------------------------------------------------------------------------------


def write_run(tmp_path, cases, e0, e1):
    (tmp_path / "cases.jsonl").write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8"
    )
    run = tmp_path / "run"
    run.mkdir()
    rows = []
    for arm, per_case in (("e0", e0), ("e1", e1)):
        for cid, items in per_case.items():
            for rep, (model, resp) in enumerate(items, 1):
                rows.append(
                    {"arm": arm, "case_id": cid, "rep": rep, "key": f"{arm}{cid}{rep}",
                     "version": f"v-{arm}", "status": "ok", "served_model": model,
                     "latency_s": 1.5, "response": resp}
                )  # fmt: skip
    rows.append({"arm": "e1", "case_id": "A", "rep": 1, "key": "err", "status": "error",
                 "cause": "503", "version": "v-e1"})  # fmt: skip
    (run / "responses.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    (run / "run.json").write_text(
        json.dumps(
            [
                {"arm": "e0", "model": "m", "route": "custom base URL (GMS)"},
                {"arm": "e1", "model": "m", "route": "custom base URL (GMS)"},
            ]
        )
    )
    return run


@pytest.mark.django_db
def test_command_scores_both_arms_and_writes_no_sentence(tmp_path):
    e0 = {
        "A": [("m", response("cough", "phlegm"))] * 3,
        "B": [("m", response())] * 3,
        "C": [("m", response("chest_pain"))] * 3,
    }
    direct = {"primary": "01", "alternatives": [], "emergency": False, "parsed": True}
    e1 = {"A": [("m", direct)] * 3, "B": [("m", direct)] * 3, "C": [("fb", direct)] * 3}
    run = write_run(tmp_path, CASES, e0, e1)

    call_command("dept_eval", runs=str(run), cases=str(tmp_path / "cases.jsonl"))

    score = json.loads((run / "score.json").read_text(encoding="utf-8"))
    assert score["arms"]["e0"]["accuracy"]["majority"]["allowed"] == 1.0
    # C (emergency) answered 01: allowed department, so it counts there, and as a missed emergency.
    assert score["arms"]["e1"]["accuracy"]["majority"]["allowed"] == round(2 / 3, 4)
    assert score["arms"]["e1"]["emergency"]["missed_cases_majority"] == 1
    assert score["arms"]["e1"]["fallback_answers"] == 3
    assert score["compare"]["allowed"]["e0_only"] == 1
    assert score["route"] == "custom base URL (GMS)"
    assert {m["id"] for m in score["mix"]} >= {"e0", "e1", "e0_or_e1_if_no_symptoms"}
    assert "E0·E1 섞기" in (run / "score.md").read_text(encoding="utf-8")
    written = (run / "score.json").read_text(encoding="utf-8") + (run / "score.md").read_text(
        encoding="utf-8"
    )
    for case in CASES:
        assert case["text"] not in written and case["text"][:3] not in written
    assert "비공개 파일" in (run / "score.md").read_text(encoding="utf-8")  # not the dev set


@pytest.mark.django_db
def test_partial_runs_score_only_the_answered_sentences(tmp_path):
    direct = {"primary": "01", "alternatives": [], "emergency": False, "parsed": True}
    run = write_run(
        tmp_path,
        CASES,
        {"A": [("m", response("cough", "phlegm"))]},
        {"A": [("m", direct)], "B": [("m", direct)]},
    )

    call_command("dept_eval", runs=str(run), cases=str(tmp_path / "cases.jsonl"))

    score = json.loads((run / "score.json").read_text(encoding="utf-8"))
    assert score["arms"]["e0"]["cases"] == 1
    assert score["arms"]["e0"]["accuracy"]["majority"]["allowed"] == 1.0
    assert score["arms"]["e1"]["cases"] == 2
    assert score["compare"]["allowed"]["both"] == 1  # A only


@pytest.mark.django_db
def test_command_refuses_answers_for_unknown_cases(tmp_path):
    run = write_run(tmp_path, CASES[:1], {"Z": [("m", response())]}, {})

    with pytest.raises(CommandError, match="Z"):
        call_command("dept_eval", runs=str(run), cases=str(tmp_path / "cases.jsonl"))


@pytest.mark.django_db
def test_missing_run_header_falls_back_to_the_model_that_answered_most(tmp_path):
    direct = {"primary": "01", "alternatives": [], "emergency": False, "parsed": True}
    run = write_run(tmp_path, CASES, {}, {"A": [("m", direct), ("m", direct), ("fb", direct)]})
    (run / "run.json").write_text("[]")

    call_command("dept_eval", runs=str(run), cases=str(tmp_path / "cases.jsonl"))

    score = json.loads((run / "score.json").read_text(encoding="utf-8"))
    assert score["models"] == {"e1": "m"} and score["arms"]["e1"]["fallback_answers"] == 1


# --- mixing E0 and E1 (v1.2, no LLM call) ---------------------------------------------------


def e0a(primary, conf, emergency=False, symptoms=1):
    return ans(primary, emergency, symptoms=symptoms) | {"confidence": conf}


def test_replay_reports_the_model_confidence():
    out = dept_eval.replay_e0(CASES[0]["text"], response("cough", "phlegm"))
    assert 0 < out["confidence"] <= 1
    assert dept_eval.replay_e0("뭔가 이상해요", response())["confidence"] is None


def test_mix_strategies_pick_per_answer_and_keep_the_emergency_or():
    e0 = {
        "A": [e0a("01", 0.9)] * 3,  # model sure and right
        "B": [e0a("23", None, symptoms=0)] * 3,  # no symptom: model never ran
        "C": [e0a("01", 0.2)] * 3,  # emergency missed by rules, low confidence
    }
    e1 = {
        "A": [ans("05")] * 3,
        "B": [ans("49")] * 3,
        "C": [ans("01", emergency=True)] * 3,  # LLM flags it but names 내과
    }
    got = {s["id"]: s for s in dept_eval.mix_compare(CASES, e0, e1)}

    assert got["e0"]["majority"]["strict"] == pytest.approx(1 / 3, abs=1e-4)
    assert got["e1"]["majority"]["strict"] == pytest.approx(1 / 3, abs=1e-4)  # B only
    # E0, E1 when no symptom: A from the model, B from the LLM; C: LLM emergency -> 24.
    assert got["e0_or_e1_if_no_symptoms"]["majority"]["strict"] == pytest.approx(1)
    assert got["e0_or_e1_if_no_symptoms"]["llm_share"] == pytest.approx(1 / 3, abs=1e-4)
    # Low confidence (< 0.5) also goes to the LLM: same picks here.
    assert got["e0_or_e1_if_conf_lt_0.5"]["majority"]["strict"] == pytest.approx(1)
    assert got["e0_or_e1_if_conf_lt_0.5"]["llm_share"] == pytest.approx(2 / 3, abs=1e-4)
    # Emergency is rules OR LLM in every mix: no miss on C.
    for s in got.values():
        if s["id"] != "e0":
            assert s["emergency"]["missed_cases"] == 0, s["id"]
    assert got["e0"]["emergency"]["missed_cases"] == 1


def test_mix_pairs_repeats_and_skips_cases_one_arm_did_not_answer():
    e0 = {"A": [e0a("01", 0.9), e0a("01", 0.9)]}
    e1 = {"A": [ans("05")], "B": [ans("49")]}
    got = {s["id"]: s for s in dept_eval.mix_compare(CASES, e0, e1)}
    assert got["e0"]["answers"] == 1 and got["e0"]["cases"] == 1
