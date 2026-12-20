"""v1.1.0 result screen (Head 12/20): the department is the main answer and the diseases are its
evidence. Additive fields only (contract 0.10.0):
- predictions[].supporting_symptoms: the user's symptoms that back each disease (from the model)
- department_summary: primary department, alternatives, one reason sentence built from symptom
  names only (never the user's own words), and the symptoms it names.
No percentage anywhere."""

import re

import pytest

from tests.contract import validate
from triage import clients, mappings, service
from triage.clients import Ranked
from triage.models import TriageSession

pytestmark = pytest.mark.django_db


class FixedML:
    def __init__(self, ranked):
        self.ranked = ranked

    def predict(self, ids, top_k=10):
        return "fixed", self.ranked


def result_for(monkeypatch, ids, ranked, emergency=False):
    monkeypatch.setattr(clients, "ml_client", FixedML(ranked))
    monkeypatch.setattr(mappings, "disease_requirements", dict)
    session = TriageSession.objects.create()
    session.symptoms = [{"symptom_id": s} for s in ids]
    if emergency:
        session.emergency = True
        session.emergency_reasons = ["가슴 통증이 있습니다."]
    return service.build_result(session)


COLD = Ranked(
    [("common_cold", 0.5), ("bronchial_asthma", 0.2), ("migraine", 0.15)],
    supporting={
        "common_cold": ["runny_nose", "cough", "headache"],
        "bronchial_asthma": ["cough"],
        "migraine": ["headache"],
    },
)
IDS = ["runny_nose", "cough", "headache", "mild_fever"]


def test_each_disease_lists_its_supporting_symptoms_with_korean_names(monkeypatch):
    result = result_for(monkeypatch, IDS, COLD)

    first = result["predictions"][0]
    assert first["supporting_symptoms"] == [
        {"symptom_id": "runny_nose", "name_ko": "콧물"},
        {"symptom_id": "cough", "name_ko": "기침"},
        {"symptom_id": "headache", "name_ko": "두통"},
    ]
    validate(result, "TriageResult")


def test_supporting_symptoms_never_include_what_the_user_did_not_say(monkeypatch):
    ranked = Ranked([("common_cold", 0.6)], supporting={"common_cold": ["cough", "chills"]})

    result = result_for(monkeypatch, ["cough"], ranked)

    assert [s["symptom_id"] for s in result["predictions"][0]["supporting_symptoms"]] == ["cough"]


def test_department_summary_names_symptoms_not_numbers(monkeypatch):
    result = result_for(monkeypatch, IDS, COLD)

    summary = result["department_summary"]
    assert summary["primary"] == {"code": "01", "name_ko": "내과"}
    assert summary["reason"] == "콧물·기침·두통 증상은 내과 진료가 적합합니다."
    assert [s["symptom_id"] for s in summary["symptoms"]] == ["runny_nose", "cough", "headache"]
    assert not re.search(r"\d+\s*%", summary["reason"])
    assert summary["primary"]["code"] == result["recommended_departments"][0]["code"]


def test_alternative_department_when_another_one_scores_enough(monkeypatch):
    result = result_for(monkeypatch, IDS, COLD)  # migraine 0.15 -> 신경과

    assert result["department_summary"]["alternatives"] == [{"code": "02", "name_ko": "신경과"}]


def test_without_model_evidence_the_reason_uses_the_given_symptoms(monkeypatch):
    result = result_for(monkeypatch, ["cough"], [("common_cold", 0.9)])

    assert result["predictions"][0]["supporting_symptoms"] == []
    assert result["department_summary"]["reason"] == "기침 증상은 내과 진료가 적합합니다."


def test_emergency_summary_points_to_the_er_only(monkeypatch):
    result = result_for(monkeypatch, ["chest_pain"], [("heart_attack", 0.9)], emergency=True)

    summary = result["department_summary"]
    assert summary["primary"]["code"] == "24"
    assert summary["alternatives"] == []
    assert summary["reason"] == "가슴 통증이 있습니다."
    validate(result, "TriageResult")


def test_dental_and_no_symptom_results_carry_a_summary_too(monkeypatch):
    session = TriageSession.objects.create()
    for result in (service.dental_result(session), service.no_symptom_result(session)):
        summary = result["department_summary"]
        assert summary["primary"]["code"] == result["recommended_departments"][0]["code"]
        assert summary["alternatives"] == [] and summary["symptoms"] == []
        validate(result, "TriageResult")
