"""T15: red-flag rules. Emergency recall on the case table must be 100%."""

import csv
from pathlib import Path

import pytest
import yaml

from safety.red_flags import RULES_PATH, Observation, check, load_rules
from triage.data import RISK_FACTORS

CASES = yaml.safe_load((Path(RULES_PATH).parent / "cases.yaml").read_text(encoding="utf-8"))
DATA = Path(__file__).resolve().parents[2] / "data"
SYMPTOMS_CSV = DATA / "mappings" / "symptoms.csv"
# v1.2 (2026-12-23): rules may also use ids of the expanded dictionary draft. In production
# (symptoms.csv) those ids are never extracted, so the rules stay dormant until it is switched.
DRAFT_CSV = DATA / "v12" / "symptoms_draft.csv"
V12_RULES = {
    "pregnancy_bleeding",
    "severe_pregnancy_pain",
    "seizure",
    "fainting",
    "allergic_lip_swelling",
    "uncontrolled_bleeding",
}


def obs(case):
    return [Observation(s["symptom_id"], s.get("severity")) for s in case["symptoms"]]


def test_emergency_recall_is_100_percent():
    emergencies = [c for c in CASES if c["expect_emergency"]]
    missed = [c["name"] for c in emergencies if not check(obs(c)).is_emergency]

    assert len(emergencies) >= 20
    assert missed == [], f"recall {1 - len(missed) / len(emergencies):.2%}, missed: {missed}"


@pytest.mark.parametrize(
    "case", [c for c in CASES if not c["expect_emergency"]], ids=lambda c: c["name"]
)
def test_non_emergency_cases_do_not_fire(case):
    assert check(obs(case)).is_emergency is False


def test_every_rule_is_covered_by_an_emergency_case():
    fired = {r for c in CASES if c["expect_emergency"] for r in check(obs(c)).rule_ids}

    assert fired == {r.id for r in load_rules()}


def test_rules_use_known_symptoms_have_sources_and_no_risk_factors():
    known = set()
    for path in (SYMPTOMS_CSV, DRAFT_CSV):
        with path.open(encoding="utf-8") as f:
            known |= {r["symptom_id"] for r in csv.DictReader(f)}
    for rule in load_rules():
        assert rule.symptom_ids() <= known, rule.id
        assert not rule.symptom_ids() & set(RISK_FACTORS), rule.id
        assert rule.source and rule.reason_ko, rule.id


def test_result_carries_korean_reasons_and_119_guidance():
    result = check([Observation("chest_pain"), Observation("breathlessness")])

    assert result.is_emergency and result.reasons
    assert result.call_number == "119" and "119" in result.message
    assert "진단" not in " ".join([result.message, *result.reasons])


def test_severity_condition_only_fires_when_severe():
    assert check([Observation("abdominal_pain", "mild")]).is_emergency is False
    assert check([Observation("abdominal_pain", "severe")]).is_emergency is True


def test_v12_rules_exist_and_the_first_twelve_are_unchanged():
    ids = [r.id for r in load_rules()]
    assert V12_RULES <= set(ids)
    assert ids[:12] == [
        "altered_consciousness", "stroke_signs", "chest_pain", "severe_breathlessness",
        "hemoptysis", "gi_bleeding", "bloody_stool_with_shock_signs", "severe_dehydration",
        "acute_liver_failure", "allergic_face_swelling", "sudden_vision_loss", "acute_abdomen",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("symptoms", "rule"),
    [
        ([("spotting_or_bleeding_during_pregnancy", None)], "pregnancy_bleeding"),
        ([("pain_during_pregnancy", "severe")], "severe_pregnancy_pain"),
        ([("uterine_contractions", "severe")], "severe_pregnancy_pain"),
        ([("seizures", None), ("eye_deviation", None)], "seizure"),
        ([("fainting", None)], "fainting"),
        ([("lip_swelling", None), ("allergic_reaction", None)], "allergic_lip_swelling"),
        ([("uncontrolled_bleeding", None)], "uncontrolled_bleeding"),
    ],
)
def test_v12_rules_fire(symptoms, rule):
    assert rule in check([Observation(s, sev) for s, sev in symptoms]).rule_ids


@pytest.mark.parametrize(
    "symptoms",
    [
        [("pain_during_pregnancy", "mild")],
        [("lip_swelling", None)],
        [("eye_deviation", None)],  # alone: undecided (review R4), not a rule yet
        [("loss_of_sensation", "severe")],  # R6 on hold
        [("double_vision", "severe")],  # R7 on hold
    ],
)
def test_v12_rules_do_not_fire_without_their_condition(symptoms):
    assert check([Observation(s, sev) for s, sev in symptoms]).is_emergency is False
