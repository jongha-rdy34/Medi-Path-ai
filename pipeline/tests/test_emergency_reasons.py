"""v1.1.0 (Head 12/20): 응급 의심 22.8% — is it over-warning? The report splits emergency consults
into ones a red-flag rule explains (ml-service/safety/red_flags.yaml, evaluated again on the stored
symptom ids) and ones only the LLM flagged, with counts per rule and the symptom ids of the
LLM-only ones. Nothing new is stored: the LLM's reason text is never kept."""

from datetime import date

import pytest
from test_consult import _consult

from consult import aggregate, report


def em(i, *symptoms):
    items = [dict(s) for s in symptoms]
    return _consult(i, emergency=True, symptoms=items, disease="heart_attack", region="")


@pytest.fixture
def rows():
    return [
        em(1, {"symptom_id": "chest_pain"}),
        em(2, {"symptom_id": "chest_pain"}, {"symptom_id": "slurred_speech"}),
        em(3, {"symptom_id": "breathlessness", "severity": "severe"}),
        em(4, {"symptom_id": "breathlessness"}, {"symptom_id": "cough"}),  # not severe: LLM only
        em(5, {"symptom_id": "headache"}),
        _consult(6),  # not an emergency
    ]


def test_rules_are_read_from_the_safety_file():
    rules = aggregate.load_red_flags()

    assert {"chest_pain", "stroke_signs", "severe_breathlessness"} <= {r["id"] for r in rules}


def test_emergency_split_into_rule_and_llm_only(rows):
    got = aggregate.emergency_reasons(rows, aggregate.load_red_flags())

    assert got["rule"] == 3 and got["llm_only"] == 2
    assert got["rules"][0] == {"key": "chest_pain", "count": 2}
    assert {"key": "stroke_signs", "count": 1} in got["rules"]
    assert {"key": "severe_breathlessness", "count": 1} in got["rules"]
    assert got["llm_only_symptoms"][0]["count"] == 1  # breathlessness, cough, headache once each
    assert {r["key"] for r in got["llm_only_symptoms"]} == {"breathlessness", "cough", "headache"}


def test_daily_stats_and_report_carry_the_split(spark, rows):
    stats = aggregate.daily_stats(spark, rows, [])

    assert stats["emergency"]["count"] == 5
    assert stats["emergency"]["reasons"]["llm_only"] == 2
    md = report.render(
        date(2026, 12, 20),
        stats,
        aggregate.error_analysis(spark, []),
        aggregate.opinion_stats([]),
        review_count=0,
        names={"departments": {}, "diseases": {}, "symptoms": {"headache": "두통"}},
    )
    assert "## 응급 의심 이유" in md
    assert "| 규칙 | 3 |" in md and "| LLM만 | 2 |" in md
    assert "| chest_pain | 2 |" in md
    assert "두통 (headache)" in md


def test_empty_region_is_labelled_as_not_collected(spark, rows):
    regions = {r["key"] for r in aggregate.daily_stats(spark, rows, [])["region"]}

    assert "(미수집)" in regions and "(없음)" not in regions
