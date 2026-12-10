"""ingest (hash check), version naming, train, evaluate, promote decision, registry, report."""

import json
from datetime import date

import pytest

from retrain import config
from retrain.evaluate import evaluate_model
from retrain.ingest import IngestError, verify_file
from retrain.promote import decide, record
from retrain.report import render
from retrain.train_step import train_model, version_name
from retrain.trainset import build_reference

RULE = config.PromotionRule()


def metrics(group=1.0, noise=0.99, short=0.95):
    return {
        "group_test": {"rows": 41, "top1": group, "top3": group},
        "noise_test": {"rows": 205, "top1": noise, "top3": noise},
        "short_test": {"rows": 317, "top1": short - 0.1, "top3": short},
    }


def test_verify_file_accepts_the_pinned_hash_and_rejects_others(tmp_path):
    f = tmp_path / "x.csv"
    f.write_bytes(b"abc")
    sha_abc = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    assert verify_file(f, sha_abc)["sha256"] == sha_abc
    with pytest.raises(IngestError, match="sha256"):
        verify_file(f, "0" * 64)
    with pytest.raises(IngestError, match="missing"):
        verify_file(tmp_path / "nope.csv", sha_abc)


def test_version_name_uses_date_and_six_chars_of_the_run():
    v = version_name(date(2026, 12, 9), "manual__2026-12-09T10:00:00+00:00")

    assert v.startswith("dropout-2026.12.09-") and len(v.split("-")[-1]) == 6
    assert v == version_name(date(2026, 12, 9), "manual__2026-12-09T10:00:00+00:00")
    assert v != version_name(date(2026, 12, 9), "manual__2026-12-09T11:00:00+00:00")
    assert version_name(date(2026, 12, 9), "a1b2c3d4e5") == "dropout-2026.12.09-a1b2c3"


def test_train_and_evaluate_on_sets(tmp_path, training_csv):
    sets = build_reference(training_csv)

    model = train_model(sets["fit"], "dropout-test-000000", tmp_path)
    result = evaluate_model(model, sets)

    assert (tmp_path / "dropout-test-000000.joblib").exists()
    assert set(result) == {"group_test", "noise_test", "short_test"}
    assert all(0 <= result[s]["top1"] <= result[s]["top3"] <= 1 for s in result)


def test_better_or_equal_model_is_a_candidate():
    verdict, reasons = decide(metrics(short=0.96), metrics(short=0.95), RULE)

    assert verdict == "candidate" and reasons == []


def test_equal_metrics_at_the_boundary_are_a_candidate():
    assert decide(metrics(short=0.90), metrics(short=0.90), RULE)[0] == "candidate"


def test_any_drop_rejects():
    verdict, reasons = decide(metrics(noise=0.98), metrics(noise=0.99), RULE)

    assert verdict == "rejected" and any("noise_test" in r for r in reasons)


def test_short_below_floor_rejects_even_if_not_worse():
    verdict, reasons = decide(metrics(short=0.89), metrics(short=0.85), RULE)

    assert verdict == "rejected" and any("0.9" in r for r in reasons)


def test_tolerance_is_configurable():
    rule = config.PromotionRule(tolerance=0.02)

    assert decide(metrics(noise=0.98), metrics(noise=0.99), rule)[0] == "candidate"


def test_registry_appends_entries(tmp_path):
    reg = tmp_path / "registry.json"
    for i in range(2):
        record(reg, {"version": f"v{i}", "verdict": "candidate"})

    data = json.loads(reg.read_text())
    assert [e["version"] for e in data["entries"]] == ["v0", "v1"]
    assert all("recorded_at" in e for e in data["entries"])


def test_report_shows_both_models_and_the_decision():
    md = render(
        {
            "run_id": "manual__x",
            "version": "dropout-2026.12.09-abcdef",
            "current_version": "dropout-2026.11.0",
            "new": metrics(short=0.96),
            "current": metrics(short=0.95),
            "verdict": "candidate",
            "reasons": [],
            "rule": RULE.__dict__,
            "stages": [{"stage": "dedupe", "rows": 304, "seconds": 0.5}],
            "sets": {"fit": {"rows": 3371, "sha256": "x" * 64}},
        }
    )

    assert "dropout-2026.12.09-abcdef" in md and "dropout-2026.11.0" in md
    assert "승격 후보" in md and "0.9600" in md and "dedupe" in md
    assert "MODEL_VERSION" in md
