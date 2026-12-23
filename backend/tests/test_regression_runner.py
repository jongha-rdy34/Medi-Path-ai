"""The v1.1.0 regression runner (triage_regression): case file shape, answers, checks.

The runner itself calls the real LLM; here it runs on the stub clients only to prove the
plumbing works.
"""

import json

import pytest
from django.core.management import call_command

from triage import mappings
from triage.management.commands.triage_regression import answer_cards, check
from triage.regression_cases import CASES

pytestmark = pytest.mark.django_db

KEYS = {
    "top_any",
    "top1_any",
    "top_none",
    "symptoms_none",
    "alternatives_all",
    "department_any",
    "emergency",
    "max_question_turns",
}


def test_cases_with_known_ids():
    assert len(CASES) == 22  # v1.1.0 14 + v1.1.1 8
    assert len({c["id"] for c in CASES}) == 22
    diseases, departments = mappings.diseases(), mappings.departments()
    symptoms = mappings.symptom_names()
    for c in CASES:
        assert set(c["expect"]) <= KEYS, c["id"]
        for key in ("top_any", "top1_any", "top_none"):
            assert set(c["expect"].get(key, [])) <= set(diseases), c["id"]
        assert set(c["expect"].get("department_any", [])) <= set(departments), c["id"]
        assert set(c["expect"].get("symptoms_none", [])) <= set(symptoms), c["id"]


def test_answers_pick_matching_chips_like_the_screen():
    questions = [
        {"question_id": "q1", "text": "언제부터?", "choices": ["오늘", "1~2일 전"]},
        {"question_id": "q2", "text": "함께?", "choices": ["기침", "콧물", "설사"], "multi": True},
        {"question_id": "q3", "text": "정도?", "choices": ["약함", "심함"]},
    ]
    text = answer_cards(questions, ["1~2일", "기침", "콧물"])
    assert text == "언제부터? → 1~2일 전 / 함께? → 기침, 콧물 / 정도? → 잘 모르겠어요"


def test_check_names_each_failed_expectation():
    out = {
        "top": ["tuberculosis", "common_cold"],
        "department": "01",
        "emergency": False,
        "question_turns": 3,
        "reached_result": True,
    }
    expect = {
        "top_any": ["common_cold"],
        "top1_any": ["common_cold"],
        "top_none": ["tuberculosis"],
        "department_any": ["01"],
        "emergency": False,
        "max_question_turns": 2,
    }
    assert check(expect, out) == ["top1_any", "top_none", "max_question_turns"]
    assert check({}, out | {"reached_result": False}) == ["no_result"]


def test_check_symptoms_none():
    out = {
        "top": [],
        "department": "02",
        "emergency": False,
        "question_turns": 1,
        "reached_result": True,
        "symptoms": ["headache", "altered_sensorium"],
    }
    assert check({"symptoms_none": ["altered_sensorium"]}, out) == ["symptoms_none"]
    assert check({"symptoms_none": ["neck_pain"]}, out) == []


def test_check_alternatives_all():
    out = {
        "top": [],
        "department": "05",
        "emergency": False,
        "question_turns": 0,
        "reached_result": True,
        "alternatives": ["11"],
    }
    assert check({"alternatives_all": ["11"]}, out) == []
    assert check({"alternatives_all": ["11"]}, out | {"alternatives": []}) == ["alternatives_all"]


def test_confirmed_cases_cover_the_five_types_and_emergency_first():
    # Confirmed by the user (medical professional) on 2026-12-23; not to be changed to fit results.
    confirmed = {c["id"]: c["expect"] for c in CASES if c.get("confirmed") == "2026-12-23"}

    assert confirmed["N1-named-department"]["department_any"] == ["14"]
    assert confirmed["N2-child-fall"]["department_any"] == ["05"]
    assert confirmed["N2-child-fall"]["alternatives_all"] == ["11"]
    assert confirmed["N3-head-injury-vomit"]["emergency"] is True
    assert confirmed["K1-back-acne"]["department_any"] == ["14"]
    assert confirmed["G1-reflux-headache"]["department_any"] == ["01"]
    assert confirmed["N4-named-department-emergency"]["emergency"] is True
    assert confirmed["N5-head-injury-no-warning"]["department_any"] == ["06"]


def test_runs_end_to_end_on_stub_clients(tmp_path):
    out = tmp_path / "r.json"
    call_command("triage_regression", "--only", "C8-chest-pain", "--out", str(out))
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["total"] == 1
    assert data["cases"][0]["emergency"] is True  # stub: 가슴 -> chest_pain -> rule
