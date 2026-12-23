"""v1.1.0 P0 (Claude feedback 2-1, TS_2): a disease whose required signs are all missing is not
shown and does not count toward the department (data/mappings/disease_requirements.csv).

The model is unchanged (no retraining). Examples from the regression run:
- 복통 + 미열 + 메스꺼움 -> A형 간염 0.73 (training rows of hepatitis A have exactly these)
- 허리 통증 -> 경추증, 뎅기열 / 두통 -> 뇌출혈 / 식은땀 + 어지럼 + 두근거림 -> 심근경색, 경추증
- 미열 + 기침 (1~2일) -> 결핵
"""

import pytest

from triage import clients, mappings, service

pytestmark = pytest.mark.django_db


class FixedML:
    def __init__(self, ranked):
        self.ranked = ranked

    def predict(self, ids, top_k=10):
        return "fixed", self.ranked


def result_for(monkeypatch, symptoms, ranked):
    monkeypatch.setattr(clients, "ml_client", FixedML(ranked))
    session = service.TriageSession.objects.create()
    session.symptoms = symptoms
    return service.build_result(session)


def top(result):
    return [p["disease_id"] for p in result["predictions"]]


def test_every_rule_names_known_ids():
    known = set(mappings.diseases())
    with open(mappings._path("symptoms.csv"), encoding="utf-8") as f:
        symptoms = {line.split(",")[0] for line in f}
    for disease, rule in mappings.disease_requirements().items():
        assert disease in known
        assert rule.any_of | rule.long_any_of <= symptoms, disease


def test_hepatitis_needs_a_jaundice_sign(monkeypatch):
    ranked = [("hepatitis_a", 0.73), ("chronic_cholestasis", 0.1), ("gastroenteritis", 0.05)]
    plain = [{"symptom_id": s} for s in ("abdominal_pain", "mild_fever", "nausea")]

    assert top(result_for(monkeypatch, plain, ranked)) == ["gastroenteritis"]
    yellow = plain + [{"symptom_id": "yellowish_skin"}]
    assert top(result_for(monkeypatch, yellow, ranked))[0] == "hepatitis_a"


def test_tuberculosis_needs_two_weeks_of_cough_or_a_strong_sign(monkeypatch):
    ranked = [("tuberculosis", 0.26), ("bronchial_asthma", 0.11), ("common_cold", 0.05)]
    short = [{"symptom_id": "cough", "duration_days": 1}, {"symptom_id": "mild_fever"}]
    long = [{"symptom_id": "cough", "duration_days": 14}, {"symptom_id": "mild_fever"}]
    blood = [{"symptom_id": "cough"}, {"symptom_id": "blood_in_sputum"}]

    assert "tuberculosis" not in top(result_for(monkeypatch, short, ranked))
    assert top(result_for(monkeypatch, long, ranked))[0] == "tuberculosis"
    assert top(result_for(monkeypatch, blood, ranked))[0] == "tuberculosis"


def test_low_back_pain_shows_no_neck_or_tropical_disease(monkeypatch):
    # arthritis has no key-sign rule (v1.1.1: migraine now needs a headache, so it is not used here).
    ranked = [("cervical_spondylosis", 0.3), ("dengue", 0.19), ("arthritis", 0.05)]

    result = result_for(monkeypatch, [{"symptom_id": "back_pain"}], ranked)

    assert top(result) == ["arthritis"]


def test_hypoglycemia_comes_first_without_chest_pain_or_neck_pain(monkeypatch):
    """TS_2: 식은땀 + 어지럼 + 두근거림."""
    ranked = [
        ("heart_attack", 0.157),
        ("cervical_spondylosis", 0.144),
        ("hypoglycemia", 0.127),
        ("hypertension", 0.122),
    ]
    ids = ("sweating", "dizziness", "palpitations")

    result = result_for(monkeypatch, [{"symptom_id": s} for s in ids], ranked)

    # 고혈압 also needs 흉통 or 균형 상실 since v1.1.0 (12/20 live: 13/57 first place)
    assert top(result) == ["hypoglycemia"]


def test_filtered_diseases_do_not_pick_the_department(monkeypatch):
    """뇌출혈(응급의학과) no longer outweighs the rest for a plain headache."""
    ranked = [("paralysis_brain_hemorrhage", 0.4), ("migraine", 0.3), ("hypertension", 0.2)]

    result = result_for(monkeypatch, [{"symptom_id": "headache"}], ranked)

    assert top(result) == ["migraine"]  # 고혈압 needs 흉통 or 균형 상실
    assert result["recommended_departments"][0]["code"] == "02"  # 신경과


def test_when_every_candidate_fails_the_original_ranking_is_kept(monkeypatch):
    ranked = [("cervical_spondylosis", 0.3), ("dengue", 0.2)]

    result = result_for(monkeypatch, [{"symptom_id": "back_pain"}], ranked)

    assert top(result) == ["cervical_spondylosis", "dengue"]  # dengue 0.2 is "보통"


def test_red_flag_symptoms_still_show_the_serious_disease(monkeypatch):
    ranked = [("paralysis_brain_hemorrhage", 0.5), ("migraine", 0.2)]
    ids = ("headache", "weakness_of_one_body_side")

    result = result_for(monkeypatch, [{"symptom_id": s} for s in ids], ranked)

    assert top(result)[0] == "paralysis_brain_hemorrhage"


def test_fallback_when_only_hidden_diseases_are_left(monkeypatch):
    """Sensitive diseases are hidden on screen, so they cannot be all that is left."""
    ranked = [("hepatitis_b", 0.5), ("cervical_spondylosis", 0.3), ("dengue", 0.1)]
    ids = ("yellowish_skin", "back_pain")

    result = result_for(monkeypatch, [{"symptom_id": s} for s in ids], ranked)

    # dengue 0.1 is "낮음" and rare in Korea: not shown (v1.1.0)
    assert top(result) == ["cervical_spondylosis"]


def test_chickenpox_needs_a_rash_or_itching(monkeypatch):
    """C2/TS3 regression: 수두 showed for 복통 + 미열 and for plain 졸림."""
    ranked = [("chicken_pox", 0.3), ("peptic_ulcer", 0.2), ("typhoid", 0.1)]
    no_rash = [{"symptom_id": "abdominal_pain"}, {"symptom_id": "mild_fever"}]
    rash = [*no_rash, {"symptom_id": "skin_rash"}]

    assert "chicken_pox" not in top(result_for(monkeypatch, no_rash, ranked))
    assert top(result_for(monkeypatch, rash, ranked))[0] == "chicken_pox"
