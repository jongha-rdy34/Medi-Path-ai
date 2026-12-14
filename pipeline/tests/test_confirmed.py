"""D: confirmed feedback from HDFS (`confirmed_labels`, written by daily_consult_report) as an
optional input of retrain_triage. Only what a person confirmed (4-5 points or the department
they visited); the model's own guesses and app opinions never become labels.

The labels are departments, while the model learns diseases, so they are used as a reference
metric (department agreement of the new and the current model), not as training rows."""

from __future__ import annotations

from datetime import date

import pytest

from retrain import confirmed

DEPT = {"common_cold": ("01", ()), "migraine": ("02", ("01",)), "acne": ("14", ())}


class FakeModel:
    def __init__(self, answer):
        self.answer = answer

    def predict(self, symptom_ids, top_k):
        return [(self.answer(symptom_ids), 0.9)], []


def rows(n, dept="01", ids=("cough",), source="live"):
    return [
        {
            "symptom_ids": list(ids),
            "department_code": dept,
            "source": source,
            "label_kind": "helpful",
        }
        for _ in range(n)
    ]


def test_agreement_counts_main_and_alternative_departments():
    data = rows(2, "01", ["cough"]) + rows(1, "01", ["headache"]) + rows(1, "14", ["headache"])
    model = FakeModel(lambda ids: "common_cold" if "cough" in ids else "migraine")

    got = confirmed.department_agreement(model, data, DEPT)

    # cough -> 내과 (2 of 2), headache -> 신경과 with 내과 as an alternative (1 of 2)
    assert got == {"rows": 4, "top1": 0.75}


def test_minimum_sample_size_and_simulated_rows():
    model = FakeModel(lambda ids: "common_cold")
    data = rows(3) + rows(5, source="simulated")

    small = confirmed.evaluate(model, model, data, DEPT, min_samples=4, include_simulated=False)
    demo = confirmed.evaluate(model, model, data, DEPT, min_samples=4, include_simulated=True)

    assert small == {
        "rows": 3,
        "min_samples": 4,
        "used": False,
        "reason": "확인된 피드백 3건 < 최소 4건",
    }
    assert demo["used"] is True and demo["rows"] == 8
    assert demo["new"] == {"rows": 8, "top1": 1.0} and demo["current"] == demo["new"]


def test_off_when_no_source_is_configured(monkeypatch):
    monkeypatch.delenv("CONFIRMED_LABELS", raising=False)

    assert confirmed.load_rows(spark=None) is None


def test_reads_every_hdfs_partition(spark, tmp_path, monkeypatch):
    from consult import lake

    base = f"file://{tmp_path}"
    for d in (date(2026, 12, 9), date(2026, 12, 10)):
        lake.write_rows(
            spark,
            base,
            "confirmed_labels",
            d,
            [
                {
                    "consult_id": 1,
                    "symptom_ids": ["cough"],
                    "department_code": "01",
                    "label_kind": "visited",
                    "rating": 2,
                    "source": "simulated",
                }
            ],
        )
    monkeypatch.setenv("CONFIRMED_LABELS", f"{base}/confirmed_labels")

    got = confirmed.load_rows(spark)

    assert len(got) == 2 and got[0]["symptom_ids"] == ["cough"]


def test_empty_folder_after_retention_purge_is_not_an_error(spark, tmp_path, monkeypatch):
    # drop_older removes every dt= partition but leaves the table folder behind.
    (tmp_path / "confirmed_labels").mkdir()
    monkeypatch.setenv("CONFIRMED_LABELS", f"file://{tmp_path}/confirmed_labels")

    assert confirmed.load_rows(spark) == []


def test_report_section():
    from retrain.report import confirmed_section

    used = {
        "rows": 250,
        "min_samples": 200,
        "used": True,
        "new": {"rows": 250, "top1": 0.81},
        "current": {"rows": 250, "top1": 0.8},
    }
    text = "\n".join(confirmed_section(used))
    assert "250건" in text and "0.8100" in text and "승격 판정에는 쓰지 않습니다" in text
    off = "\n".join(
        confirmed_section(
            {
                "rows": 3,
                "min_samples": 200,
                "used": False,
                "reason": "확인된 피드백 3건 < 최소 200건",
            }
        )
    )
    assert "3건 < 최소 200건" in off
    assert confirmed_section(None) == []


@pytest.mark.parametrize("value,expected", [("", 200), ("50", 50)])
def test_min_samples_from_env(monkeypatch, value, expected):
    monkeypatch.setenv("CONFIRMED_MIN_SAMPLES", value)
    assert confirmed.min_samples() == expected
