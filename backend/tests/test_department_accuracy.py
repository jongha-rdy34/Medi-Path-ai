"""v1.1.0 (Head 12/20, 2순위): the department is the main answer, so it must not follow a pile of
small disease probabilities away from what the user complained about.

- 주증상(the first symptom) maps to a department (data/mappings/symptom_department.csv):
  어지럼 -> 신경과/이비인후과, 허리·목·관절 -> 정형외과. It wins unless the top disease is at
  least "보통" and is backed by that same symptom (then the model's department stays).
- A "낮음" candidate is hidden when it is rare in Korea or nothing the user said backs it
  (말라리아, 치핵, 편두통 for 허리 통증).
Live cases: bppv -> 내과 but visited 신경과 (2), C6 허리 -> 내과 (#85 regression)."""

import pytest

from triage import clients, mappings, service
from triage.clients import Ranked
from triage.models import TriageSession

pytestmark = pytest.mark.django_db


class FixedML:
    def __init__(self, ranked):
        self.ranked = ranked

    def predict(self, ids, top_k=10):
        return "fixed", self.ranked


def result_for(monkeypatch, ids, ranked):
    monkeypatch.setattr(clients, "ml_client", FixedML(ranked))
    session = TriageSession.objects.create()
    session.symptoms = [{"symptom_id": s} for s in ids]
    return service.build_result(session)


def dept(result):
    return result["recommended_departments"][0]["code"]


def top(result):
    return [p["disease_id"] for p in result["predictions"]]


# Real dropout-2026.11.0 output (top 6) with supporting symptoms, 2026-12-21.
BACK = Ranked(
    [
        ("cervical_spondylosis", 0.301),
        ("dengue", 0.187),
        ("migraine", 0.021),
        ("hemorrhoids", 0.019),
        ("hyperthyroidism", 0.019),
        ("diabetes", 0.018),
    ],
    supporting={"cervical_spondylosis": ["back_pain"], "dengue": ["back_pain"]},
)
DIZZY_NAUSEA = Ranked(
    [
        ("hypertension", 0.152),
        ("cervical_spondylosis", 0.137),
        ("hepatitis_c", 0.081),
        ("chronic_cholestasis", 0.072),
        ("hypothyroidism", 0.064),
        ("bppv", 0.061),
    ],
    supporting={
        "hypertension": ["dizziness"],
        "cervical_spondylosis": ["dizziness"],
        "hepatitis_c": ["nausea"],
        "chronic_cholestasis": ["nausea"],
        "hypothyroidism": ["dizziness"],
        "bppv": ["nausea"],
    },
)
HEAD_DIZZY = Ranked(
    [
        ("hypertension", 0.718),
        ("cervical_spondylosis", 0.034),
        ("paralysis_brain_hemorrhage", 0.028),
        ("malaria", 0.026),
        ("migraine", 0.022),
        ("hypothyroidism", 0.021),
    ],
    supporting={
        "hypertension": ["dizziness", "headache"],
        "cervical_spondylosis": ["dizziness"],
        "paralysis_brain_hemorrhage": ["headache"],
        "malaria": ["headache"],
        "migraine": ["headache"],
        "hypothyroidism": ["dizziness"],
    },
)
COLD = Ranked(
    [("common_cold", 0.615), ("bronchial_asthma", 0.046), ("migraine", 0.03)],
    supporting={"common_cold": ["headache", "runny_nose", "cough"], "migraine": ["headache"]},
)


def test_low_back_pain_goes_to_orthopedics_with_no_unrelated_disease(monkeypatch):
    result = result_for(monkeypatch, ["back_pain"], BACK)

    assert dept(result) == "05"
    assert top(result) == []  # 경추증·뎅기열 fail their rules, the rest back nothing said
    summary = result["department_summary"]
    assert summary["reason"] == "허리·등 통증 증상은 정형외과 진료가 적합합니다."
    assert {"code": "21", "name_ko": "재활의학과"} in summary["alternatives"]


def test_dizziness_goes_to_neurology_or_ent(monkeypatch):
    result = result_for(monkeypatch, ["dizziness", "nausea"], DIZZY_NAUSEA)

    assert dept(result) == "02"
    alternatives = [a["code"] for a in result["department_summary"]["alternatives"]]
    assert alternatives[0] == "13"
    assert "hypertension" not in top(result)


def test_headache_with_dizziness_does_not_put_hypertension_first(monkeypatch):
    result = result_for(monkeypatch, ["headache", "dizziness"], HEAD_DIZZY)

    assert "hypertension" not in top(result)
    assert "malaria" not in top(result)
    assert dept(result) == "02"


def test_hypertension_stays_with_chest_pain_or_loss_of_balance(monkeypatch):
    ids = ["headache", "dizziness", "loss_of_balance"]

    assert top(result_for(monkeypatch, ids, HEAD_DIZZY))[0] == "hypertension"


def test_model_department_stays_when_the_top_disease_explains_the_main_symptom(monkeypatch):
    result = result_for(monkeypatch, ["headache", "runny_nose", "cough"], COLD)

    assert dept(result) == "01"
    assert top(result)[0] == "common_cold"


def test_low_candidates_without_backing_or_rare_in_korea_are_hidden(monkeypatch):
    ranked = Ranked(
        [("common_cold", 0.6), ("malaria", 0.1), ("hemorrhoids", 0.05)],
        supporting={"common_cold": ["cough"], "malaria": ["cough"]},
    )

    assert top(result_for(monkeypatch, ["cough"], ranked)) == ["common_cold"]


def test_without_model_backing_only_rare_low_candidates_are_hidden(monkeypatch):
    ranked = [("common_cold", 0.6), ("malaria", 0.1), ("bronchial_asthma", 0.05)]

    assert top(result_for(monkeypatch, ["cough"], ranked)) == ["common_cold", "bronchial_asthma"]


def test_emergency_department_is_untouched(monkeypatch):
    monkeypatch.setattr(clients, "ml_client", FixedML(BACK))
    session = TriageSession.objects.create()
    session.symptoms = [{"symptom_id": "back_pain"}]
    session.emergency = True
    session.emergency_reasons = ["위급 신호"]

    assert dept(service.build_result(session)) == "24"


def test_every_mapped_symptom_and_department_exists():
    known = mappings.symptom_names()
    codes = mappings.departments()
    for sid, rule in mappings.symptom_departments().items():
        assert sid in known and rule.code in codes
        assert all(c in codes for c in rule.alternatives)


def test_result_without_diseases_explains_the_department_without_calling_the_llm(monkeypatch):
    class NoExplain:
        def explain(self, *args):
            raise AssertionError("explain must not be called with no disease")

    monkeypatch.setattr(clients, "llm_client", NoExplain())

    result = result_for(monkeypatch, ["back_pain"], BACK)

    assert result["predictions"] == []
    assert "정형외과" in result["explanation"]
    assert "진단" not in result["explanation"].replace("의학적 진단이 아니며", "")


# v1.1.1 (12/22 live: "속이 아픈데 왜 신경과"): real dropout-2026.11.0 output, 2026-12-23. The
# training data's migraine rows list acidity and indigestion, so the model "backs" migraine with
# them. Migraine needs a headache to be shown, and a disease with key signs
# (disease_requirements.csv) is backed by the main symptom only when it is one of them.
REFLUX_HEADACHE = Ranked(
    [
        ("migraine", 0.924),
        ("gerd", 0.010),
        ("hypertension", 0.008),
        ("paralysis_brain_hemorrhage", 0.007),
        ("malaria", 0.007),
    ],
    supporting={"migraine": ["indigestion", "acidity", "headache"], "gerd": ["acidity"]},
)
REFLUX = Ranked(
    [("migraine", 0.791), ("gerd", 0.057), ("peptic_ulcer", 0.032), ("hemorrhoids", 0.005)],
    supporting={"migraine": ["indigestion", "acidity"], "gerd": ["acidity"]},
)


def test_reflux_first_with_headache_goes_to_internal_medicine(monkeypatch):
    result = result_for(monkeypatch, ["acidity", "indigestion", "headache"], REFLUX_HEADACHE)

    assert dept(result) == "01"


def test_migraine_is_not_shown_without_a_headache(monkeypatch):
    result = result_for(monkeypatch, ["acidity", "indigestion"], REFLUX)

    assert "migraine" not in top(result)
    assert dept(result) == "01"


def test_headache_first_with_migraine_stays_neurology(monkeypatch):
    result = result_for(monkeypatch, ["headache", "acidity", "indigestion"], REFLUX_HEADACHE)

    assert dept(result) == "02"
    assert top(result)[0] == "migraine"
