"""v1.2 caution tier (user decisions 2026-12-24): a screen candidate that may turn into an
emergency gets caution_notice; never together with an emergency."""

import pytest

from tests.contract import validate
from tests.test_sensitive_diseases import FixedML, SpyLLM
from triage import clients, mappings, service
from triage.models import TriageSession

pytestmark = pytest.mark.django_db

RANKED = [("allergy", 0.5), ("common_cold", 0.3), ("heart_attack", 0.15), ("migraine", 0.05)]


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(clients, "llm_client", SpyLLM())
    monkeypatch.setattr(service.mappings, "disease_requirements", dict)
    monkeypatch.setattr(service.mappings, "sensitive_disease_ids", frozenset)


def result_for(monkeypatch, ranked, symptoms, emergency=False, caution=None):
    monkeypatch.setattr(clients, "ml_client", FixedML(ranked))
    if caution is not None:
        monkeypatch.setattr(service.mappings, "caution", lambda: caution)
    session = TriageSession.objects.create(
        symptoms=[{"symptom_id": s} for s in symptoms],
        emergency=emergency,
        emergency_reasons=["위급"] if emergency else [],
    )
    return service.build_result(session)


def row(**kw):
    return mappings.CautionRow(**{"level": "soon", "reason_ko": "이유", "advice_ko": "",
                                  "condition_symptoms": frozenset(), "guidance": "",
                                  "name_notice": False, **kw})  # fmt: skip


def test_real_data_turns_caution_on_for_a_screen_candidate_above_the_floor(monkeypatch, settings):
    settings.CAUTION_MIN_PROB = 0.2
    result = result_for(monkeypatch, RANKED, ["breathlessness", "skin_rash"])

    assert result["caution"] is True
    notice = result["caution_notice"]
    assert [r["disease_id"] for r in notice["reasons"]] == ["allergy"]  # heart_attack 0.15 < 0.2
    assert "아나필락시스" in notice["reasons"][0]["reason"] and notice["reasons"][0]["advice"]
    assert notice["title"] and notice["message"] and notice["guidance"] == []
    assert "24" in [a["code"] for a in result["department_summary"]["alternatives"]]
    validate(result, "TriageResult")


def test_condition_symptoms_must_be_present(monkeypatch, settings):
    settings.CAUTION_MIN_PROB = 0.2  # heart_attack (0.15, no condition) stays under the floor
    result = result_for(monkeypatch, RANKED, ["skin_rash"])  # allergy needs breathing trouble

    assert result["caution"] is False and result["caution_notice"] is None
    validate(result, "TriageResult")


def test_no_caution_on_an_emergency(monkeypatch):
    result = result_for(monkeypatch, RANKED, ["breathlessness"], emergency=True)

    assert result["emergency"] is True and result["caution"] is False
    assert result["caution_notice"] is None


def test_guidance_and_name_notice_come_from_the_tables(monkeypatch, settings):
    settings.CAUTION_MIN_PROB = 0.1
    caution = {
        "allergy": row(guidance="burn_severity"),
        "heart_attack": row(name_notice=True),
    }
    result = result_for(monkeypatch, RANKED, ["skin_rash"], caution=caution)

    notice = result["caution_notice"]
    assert [r["disease_id"] for r in notice["reasons"]] == ["allergy", "heart_attack"]
    assert notice["reasons"][0]["advice"] is None
    assert [g["key"] for g in notice["guidance"]] == ["burn_severity"]
    assert notice["guidance"][0]["steps"] and notice["guidance"][0]["go_er"]
    by_id = {p["disease_id"]: p for p in result["predictions"]}
    assert "진단이 아닙니다" in by_id["heart_attack"]["name_notice"]
    assert "name_notice" not in by_id["allergy"]
    validate(result, "TriageResult")


def test_other_result_kinds_carry_no_caution(monkeypatch):
    session = TriageSession.objects.create(symptoms=[])
    result = service.no_symptom_result(session)
    assert result["caution"] is False and result["caution_notice"] is None
    validate(result, "TriageResult")


def test_urgent_wins_over_soon_and_uses_the_urgent_text(monkeypatch, settings):
    settings.CAUTION_MIN_PROB = 0.1
    texts = mappings.caution_texts()["common"]
    caution = {"allergy": row(level="soon"), "heart_attack": row(level="urgent")}
    result = result_for(monkeypatch, RANKED, ["skin_rash"], caution=caution)

    notice = result["caution_notice"]
    assert notice["level"] == "urgent"
    assert notice["title"] == texts["caution_urgent"]["title_ko"]
    assert notice["message"] == texts["caution_urgent"]["body_ko"]
    # urgent reasons first, soon reasons still listed
    assert [r["disease_id"] for r in notice["reasons"]] == ["heart_attack", "allergy"]
    validate(result, "TriageResult")


def test_soon_alone_uses_the_soon_text(monkeypatch, settings):
    settings.CAUTION_MIN_PROB = 0.1
    texts = mappings.caution_texts()["common"]
    result = result_for(monkeypatch, RANKED, ["skin_rash"], caution={"allergy": row(level="soon")})

    notice = result["caution_notice"]
    assert (notice["level"], notice["title"]) == ("soon", texts["caution"]["title_ko"])
    validate(result, "TriageResult")


def test_real_table_levels_are_read():
    table = mappings.caution()
    assert table["heart_attack"].level == "urgent" and table["allergy"].level == "urgent"


def test_default_floor_is_the_user_decision():
    from config import settings as config

    assert config.CAUTION_MIN_PROB == 0.2  # production model; 0.05 is for the 512-disease model
