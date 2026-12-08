"""Items that are "low" and below MIN_DISPLAY_PROB are dropped from the screen (2026-12-08).
The first item always stays; departments, probabilities and the rest are unchanged."""

import pytest

from tests.contract import validate
from tests.test_likelihood_labels import LabelSpyLLM
from tests.test_sensitive_diseases import result_for
from triage import clients, service

pytestmark = pytest.mark.django_db

# Shape of dropout-2026.11.0 output for "무릎이랑 고관절이 쑤시고 걸을 때 더 아파요":
# a near-certain first disease, then near-zero runners-up such as migraine.
KNEE_HIP = [
    ("osteoarthritis", 0.962),
    ("arthritis", 0.013),
    ("migraine", 0.004),
    ("cervical_spondylosis", 0.003),
    ("hypertension", 0.002),
]


@pytest.fixture
def spy(monkeypatch):
    llm = LabelSpyLLM()
    monkeypatch.setattr(clients, "llm_client", llm)
    return llm


def ids(result):
    return [p["disease_id"] for p in result["predictions"]]


@pytest.mark.parametrize(
    ("floor", "expected"),
    [
        (0.0, ["osteoarthritis", "arthritis", "migraine"]),
        (0.01, ["osteoarthritis", "arthritis"]),
        (0.02, ["osteoarthritis"]),
    ],
)
def test_negligible_low_items_leave_the_screen(monkeypatch, spy, settings, floor, expected):
    settings.MIN_DISPLAY_PROB = floor

    result = result_for(monkeypatch, KNEE_HIP)

    assert ids(result) == expected
    assert "migraine" not in ids(result) or floor == 0.0
    validate(result, "TriageResult")


def test_boundary_is_strictly_below(monkeypatch, spy, settings):
    settings.MIN_DISPLAY_PROB = 0.013

    assert ids(result_for(monkeypatch, KNEE_HIP)) == ["osteoarthritis", "arthritis"]


def test_first_item_always_stays(monkeypatch, spy, settings):
    settings.MIN_DISPLAY_PROB = 0.5

    assert ids(result_for(monkeypatch, [("acne", 0.04), ("psoriasis", 0.03)])) == ["acne"]


def test_medium_items_are_never_dropped(monkeypatch, spy, settings):
    settings.MIN_DISPLAY_PROB, settings.LIKELIHOOD_MEDIUM = 0.5, 0.2
    ranked = [("gerd", 0.5), ("peptic_ulcer", 0.3), ("gastroenteritis", 0.2)]

    assert ids(result_for(monkeypatch, ranked)) == ["gerd", "peptic_ulcer", "gastroenteritis"]


@pytest.mark.parametrize("floor", [0.0, 0.005, 0.01, 0.02, 0.05])
def test_department_is_the_same_whatever_the_floor(monkeypatch, spy, settings, floor):
    settings.MIN_DISPLAY_PROB = floor

    result = result_for(monkeypatch, KNEE_HIP)

    best = max(service.department_scores(KNEE_HIP).items(), key=lambda kv: kv[1])[0]
    assert result["recommended_departments"][0]["code"] == best == "05"


def test_probabilities_are_unchanged(monkeypatch, spy, settings):
    settings.MIN_DISPLAY_PROB = 0.01

    result = result_for(monkeypatch, KNEE_HIP)

    assert [p["probability"] for p in result["predictions"]] == [0.962, 0.013]


def test_explanation_uses_only_the_items_on_screen(monkeypatch, spy, settings):
    settings.MIN_DISPLAY_PROB = 0.02

    result_for(monkeypatch, KNEE_HIP)

    assert spy.calls == [(["골관절염"], ["high"])]


def test_no_order_notice_when_the_adjusted_rare_disease_left_the_screen(monkeypatch, spy, settings):
    # Without the weight malaria would be first; with it, it moves down and then falls under the
    # floor, so the screen shows no rare disease and must not show the order notice.
    settings.RARE_DISEASE_WEIGHT, settings.MIN_DISPLAY_PROB = 0.5, 0.02
    ranked = [("malaria", 0.015), ("hepatitis_a", 0.012), ("chicken_pox", 0.011)]

    result = result_for(monkeypatch, ranked)

    assert ids(result) == ["hepatitis_a"]
    assert result["order_adjusted"] is False


def test_order_notice_stays_when_the_rare_disease_is_still_on_screen(monkeypatch, spy, settings):
    from tests.test_rare_diseases import MILD_FEVER_HEADACHE_MUSCLE_PAIN

    settings.RARE_DISEASE_WEIGHT, settings.MIN_DISPLAY_PROB = 0.5, 0.02

    result = result_for(monkeypatch, MILD_FEVER_HEADACHE_MUSCLE_PAIN)

    assert ids(result)[:2] == ["hepatitis_a", "malaria"]
    assert result["order_adjusted"] is True
