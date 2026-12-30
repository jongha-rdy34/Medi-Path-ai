"""Caution floor on the production model (review 2026-12-30): 0.05 was chosen on the 512-disease
draft model; on dropout-2026.11.0 it turned urgent on for most 호흡곤란 answers. The default is
0.2 until the model changes. The rankings below are real dropout-2026.11.0 output (top 10)."""

import pytest

from tests.test_sensitive_diseases import SpyLLM
from triage import caution_floor_eval, clients, mappings, service
from triage.models import TriageSession

pytestmark = pytest.mark.django_db

RUNNY_NOSE = clients.Ranked(
    [("bronchial_asthma", 0.209), ("heart_attack", 0.157), ("pneumonia", 0.108),
     ("common_cold", 0.048), ("tuberculosis", 0.041), ("migraine", 0.02), ("hemorrhoids", 0.018),
     ("osteoarthritis", 0.017), ("hypothyroidism", 0.017), ("psoriasis", 0.016)],
    {"bronchial_asthma": ["breathlessness"], "heart_attack": ["breathlessness"],
     "pneumonia": ["breathlessness"], "common_cold": ["runny_nose"],
     "tuberculosis": ["breathlessness"]},
)  # fmt: skip
SWEATING = clients.Ranked(
    [("heart_attack", 0.716), ("pneumonia", 0.126), ("tuberculosis", 0.033),
     ("bronchial_asthma", 0.019), ("malaria", 0.018), ("hyperthyroidism", 0.016),
     ("hypoglycemia", 0.005), ("hemorrhoids", 0.003), ("osteoarthritis", 0.003),
     ("psoriasis", 0.003)],
    {"heart_attack": ["sweating", "breathlessness"], "pneumonia": ["breathlessness", "sweating"],
     "tuberculosis": ["breathlessness", "sweating"], "bronchial_asthma": ["breathlessness"],
     "malaria": ["sweating"], "hyperthyroidism": ["sweating"], "hypoglycemia": ["sweating"]},
)  # fmt: skip


class RealML:
    def __init__(self, ranked):
        self.ranked = ranked

    def predict(self, symptom_ids, top_k=3):
        return "dropout-2026.11.0", clients.Ranked(self.ranked[:top_k], self.ranked.supporting)


def result_for(monkeypatch, ranked, symptoms):
    monkeypatch.setattr(clients, "llm_client", SpyLLM())
    monkeypatch.setattr(clients, "ml_client", RealML(ranked))
    session = TriageSession.objects.create(symptoms=[{"symptom_id": s} for s in symptoms])
    return service.build_result(session)


def test_default_floor_is_for_the_production_model():
    from config import settings as config

    assert config.CAUTION_MIN_PROB == 0.2


def test_breathlessness_with_runny_nose_is_not_urgent(monkeypatch):
    result = result_for(monkeypatch, RUNNY_NOSE, ["breathlessness", "runny_nose"])
    notice = result["caution_notice"]
    assert notice is None or notice["level"] != "urgent"  # heart_attack 0.157 < 0.2


def test_breathlessness_with_sweating_is_urgent(monkeypatch):
    result = result_for(monkeypatch, SWEATING, ["breathlessness", "sweating"])
    assert result["caution_notice"]["level"] == "urgent"
    assert result["caution_notice"]["reasons"][0]["disease_id"] == "heart_attack"


def test_allergy_is_urgent():
    # It turns on only with its condition symptoms (throat swelling, breathing trouble...).
    row = mappings.caution()["allergy"]
    assert row.level == "urgent" and row.condition_symptoms


def test_floor_eval_runs_the_screen_filters_and_counts_levels(settings):
    combos = [
        {"ids": ["breathlessness", "runny_nose"], "ranked": list(RUNNY_NOSE),
         "supporting": RUNNY_NOSE.supporting},
        {"ids": ["breathlessness", "sweating"], "ranked": list(SWEATING),
         "supporting": SWEATING.supporting},
    ]  # fmt: skip
    out = {r["floor"]: r for r in caution_floor_eval.rates(combos, (0.05, 0.2))}
    assert out[0.05]["answers"] == 2 and out[0.05]["urgent"] == 2
    assert out[0.2]["urgent"] == 1 and out[0.2]["soon"] + out[0.2]["urgent"] <= 2
    assert out[0.2]["diseases"]["heart_attack"] == 1
    assert settings.CAUTION_MIN_PROB == 0.2  # restored after the run
