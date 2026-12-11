"""T50: 59 lay sentences, department accuracy of a text classifier vs the current service path.

No torch here: the BERT predictor is a plain callable (text -> HIRA code), faked in tests.
"""

import json

from triage.bert_eval import (
    DEMO,
    accuracy,
    evaluate,
    load_gold,
    nearest_rank,
    service_baseline,
    service_department,
    timed,
)

GOLD = {"acne": ("14", ()), "allergy": ("13", ("01", "14", "24")), "uti": ("15", ())}


def test_gold_reads_primary_and_alternative_codes():
    gold = load_gold()

    assert gold["fungal_infection"] == ("14", ())
    assert gold["allergy"] == ("13", ("01", "14", "24"))


def test_service_department_sums_probabilities_per_primary_department():
    # Same rule as backend/triage/service.py department_scores: 0.3+0.3 (14) beats 0.4 (13).
    ranked = [("allergy", 0.4), ("acne", 0.3), ("fungal", 0.3)]
    gold = GOLD | {"fungal": ("14", ())}

    assert service_department(ranked, gold) == "14"
    assert service_department([], gold) is None


def test_accuracy_strict_and_with_alternative_departments():
    rows = [("14", "acne"), ("01", "allergy"), (None, "uti"), ("13", "allergy")]

    assert accuracy(rows, GOLD) == {"n": 4, "strict": 0.5, "with_alt": 0.75}


def test_nearest_rank_percentile():
    values = [5, 1, 4, 2, 3, 6, 7, 8, 9, 10]

    assert nearest_rank(values, 50) == 5
    assert nearest_rank(values, 95) == 10
    assert nearest_rank([7.0], 95) == 7.0


def test_timed_returns_prediction_and_latency():
    code, seconds = timed(lambda text: "05", "무릎이 아파요")

    assert code == "05"
    assert seconds >= 0


def test_service_baseline_replays_saved_extraction_through_the_ranker(tmp_path):
    cases = [
        {"id": "c1", "text": "얼굴에 여드름", "disease_id": "acne"},
        {"id": "c2", "text": "소변이 따가워요", "disease_id": "uti"},
    ]
    results = tmp_path / "run.json"
    results.write_text(
        json.dumps(
            {
                "cases": [
                    {"id": "c1", "extraction": {"symptoms": [{"symptom_id": "s_acne"}]}},
                    {"id": "c2", "extraction": {"symptoms": []}},  # failed extraction
                ]
            }
        ),
        encoding="utf-8",
    )

    def ranker(ids):
        return [("acne", 0.9)] if ids == ["s_acne"] else [("allergy", 1.0)]

    assert service_baseline(cases, GOLD, ranker, results) == {"c1": "14", "c2": None}


def test_evaluate_compares_text_model_with_service_baseline():
    cases = [
        {"id": "c1", "text": "얼굴에 여드름", "disease_id": "acne"},
        {"id": "c2", "text": "소변이 따가워요", "disease_id": "uti"},
    ]
    bert = {"얼굴에 여드름": "14", "소변이 따가워요": "15"}.get

    report = evaluate(cases, GOLD, bert, {"c1": "14", "c2": None})

    assert report["bert"] == {"n": 2, "strict": 1.0, "with_alt": 1.0}
    assert report["service"] == {"n": 2, "strict": 0.5, "with_alt": 0.5}
    assert [(r["bert"], r["service"]) for r in report["cases"]] == [("14", "14"), ("15", None)]
    assert set(report["latency_ms"]) == {"p50", "p95"}


def test_demo_sentences_cover_the_four_demo_departments():
    assert [d["expected"] for d in DEMO] == ["05", "15", "14", "24"]
