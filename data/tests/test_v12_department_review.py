"""v1.2 department mapping after the user's review (2026-12-24): caution tier, cancer, overrides."""

from __future__ import annotations

import csv
from pathlib import Path

import apply_department_review as ar
import pytest

V12 = Path(__file__).resolve().parents[1] / "v12"
DRAFT_HEADER = ["disease", "name_ko", "kcd3", "department_code", "alt_department_codes",
                "shares", "patients", "flag", "review_status"]  # fmt: skip


def draft(*rows):
    return [dict(zip(DRAFT_HEADER, r, strict=True)) for r in rows]


def review(**kw):
    base = dict.fromkeys(ar.REVIEW_FIELDS, "")
    return {**base, **kw}


def test_caution_adds_the_emergency_department_and_overrides_win():
    rows = draft(
        ["aaa", "대동맥류", "I71", "07", "01|04", "", "1", "", "draft"],
        ["mi", "심근경색", "I21", "01", "", "", "1", "", "draft"],
        ["jaw", "턱 골절", "S02", "49", "", "", "1", "", "draft"],
        ["cold", "감기", "J00", "01", "", "", "1", "", "draft"],
    )
    out = {r["disease"]: r for r in ar.apply(rows, [
        review(disease="aaa", caution="Y", caution_level="urgent", caution_reason="aortic rupture"),
        review(disease="mi", caution="Y", caution_level="urgent", department_code="24", alt_department_codes="01"),
        review(disease="jaw", department_code="04", alt_department_codes="05"),
    ])}  # fmt: skip
    assert out["aaa"]["alt_department_codes"] == "01|04|24" and out["aaa"]["caution"] == "Y"
    assert (out["mi"]["department_code"], out["mi"]["alt_department_codes"]) == ("24", "01")
    assert (out["jaw"]["department_code"], out["jaw"]["alt_department_codes"]) == ("04", "05")
    assert out["jaw"]["caution"] == "" and out["cold"]["caution"] == ""
    assert {r["review_status"] for r in out.values()} == {"reviewed"}


def test_every_cancer_is_caution_with_a_name_notice_even_if_not_listed():
    rows = draft(
        ["lung cancer", "폐암", "C34", "01", "07", "", "1", "", "draft"],
        ["lymphoma", "림프종", "C83|C85", "01", "", "", "1", "", "draft"],
        ["malignant hypertension", "악성 고혈압", "I10", "01", "", "", "1", "", "draft"],
        ["osteochondroma", "골연골종", "D16", "05", "", "", "1", "", "draft"],
    )
    out = {r["disease"]: r for r in ar.apply(rows, [])}
    for d in ("lung cancer", "lymphoma"):
        assert (out[d]["caution"], out[d]["name_notice"]) == ("Y", "Y")
        assert out[d]["caution_reason"] == "malignancy" and "24" in out[d]["alt_department_codes"]
    for d in ("malignant hypertension", "osteochondroma"):
        assert (out[d]["caution"], out[d]["name_notice"]) == ("", "")


def test_unknown_disease_in_the_review_fails():
    with pytest.raises(SystemExit, match="nope"):
        ar.apply(draft(["a", "a", "J00", "01", "", "", "1", "", "draft"]), [review(disease="nope")])


def read(name):
    with (V12 / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_committed_reviewed_file_matches_the_inputs():
    expected = ar.apply(read("disease_department_draft.csv"), read("department_review.csv"))
    assert read("disease_department_reviewed.csv") == expected
    assert len(expected) == 512


def test_committed_review_uses_known_codes_and_symptoms():
    with (Path(__file__).resolve().parents[1] / "mappings/departments.csv").open(
        encoding="utf-8"
    ) as f:
        codes = {r["code"] for r in csv.DictReader(f)}
    symptoms = {r["symptom_id"] for r in read("symptoms_draft.csv")}
    for r in read("disease_department_reviewed.csv"):
        assert r["department_code"] in codes
        assert set(filter(None, r["alt_department_codes"].split("|"))) <= codes
        assert set(filter(None, r["condition_symptoms"].split("|"))) <= symptoms
        assert r["department_code"] not in r["alt_department_codes"].split("|")


def test_population_draft_names_known_diseases_with_a_sex_or_an_age():
    known = {r["disease"] for r in read("disease_department_reviewed.csv")}
    rows = read("population_draft.csv")
    assert rows and {r["disease"] for r in rows} <= known
    for r in rows:
        assert r["sex"] in {"F", "M", ""} and (r["sex"] or r["min_age"].isdigit())


def test_caution_level_is_urgent_or_soon_and_cancers_default_to_soon():
    rows = draft(
        ["lung cancer", "폐암", "C34", "01", "", "", "1", "", "draft"],
        ["mi", "심근경색", "I21", "01", "", "", "1", "", "draft"],
    )
    out = {r["disease"]: r for r in ar.apply(rows, [
        review(disease="mi", caution="Y", caution_level="urgent", caution_reason="heart attack"),
    ])}  # fmt: skip
    assert out["lung cancer"]["caution_level"] == "soon"
    assert out["mi"]["caution_level"] == "urgent"
    with pytest.raises(SystemExit, match="caution_level"):
        ar.apply(rows, [review(disease="mi", caution="Y", caution_reason="x")])


def test_committed_counts_56_caution_27_urgent_29_soon_and_24_listed():
    rows = read("disease_department_reviewed.csv")
    caution = [r for r in rows if r["caution"] == "Y"]
    assert len(caution) == 56
    assert (
        sum(r["caution_level"] == "urgent" for r in caution) == 27
    )  # allergy moved to urgent (review 2026-12-30)
    assert sum(r["caution_level"] == "soon" for r in caution) == 29
    for r in caution:
        assert "24" in (r["department_code"], *r["alt_department_codes"].split("|"))
    assert {r["caution_level"] for r in rows if r["caution"] != "Y"} == {""}


def test_sensitive_draft_names_known_diseases_with_a_proposal():
    known = {r["disease"]: r for r in read("disease_department_reviewed.csv")}
    rows = read("sensitive_diseases_draft.csv")
    assert {r["proposal"] for r in rows} <= {"hide", "review"}
    assert {r["review_status"] for r in rows} == {"draft"}
    for r in rows:
        assert r["disease"] in known and r["name_ko"] == known[r["disease"]]["name_ko"]
