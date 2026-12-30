"""Caution-tier lookup for the backend (data/mappings/caution.csv, caution_guidance.json)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import build_caution as bc
import pytest

DATA = Path(__file__).resolve().parents[1]


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def reviewed(**kw):
    base = {"disease": "x", "name_ko": "엑스", "caution": "Y", "caution_level": "soon",
            "caution_reason": "necrosis",
            "condition_symptoms": "", "guidance": "", "name_notice": ""}  # fmt: skip
    return {**base, **kw}


def test_rows_use_v12_slugs_and_v11_aliases_with_korean_text(monkeypatch):
    monkeypatch.setattr(
        bc, "V11_ALIASES", {"paralysis_brain_hemorrhage": "intracerebral hemorrhage"}
    )
    out = {r["disease_id"]: r for r in bc.rows([
        reviewed(disease="intracerebral hemorrhage", name_ko="뇌내출혈",
                 caution_reason="brain infarction", caution_level="urgent"),
        reviewed(disease="peritonitis", name_ko="복막염"),
        reviewed(disease="cold", caution=""),
    ])}  # fmt: skip
    assert set(out) == {"intracerebral_hemorrhage", "paralysis_brain_hemorrhage", "peritonitis"}
    assert (
        out["peritonitis"]["reason_ko"]
        == "복막염은 조직 괴사로 진행할 수 있어 빠른 진료가 필요합니다."
    )
    # the v1.1 alias row uses the v1.1 screen name (review 2026-12-30)
    alias = out["paralysis_brain_hemorrhage"]
    assert alias["name_ko"] == "뇌출혈로 인한 마비"
    assert alias["reason_ko"].startswith("뇌출혈로 인한 마비는 뇌압이 올라가거나")


def test_urgent_reasons_end_with_check_now_and_soon_keeps_quick_visit():
    out = {r["disease_id"]: r for r in bc.rows([
        reviewed(disease=d, caution_level="urgent") for d in bc.V11_ALIASES.values()
    ] + [reviewed(disease="peritonitis", name_ko="복막염", caution_level="soon")])}  # fmt: skip
    assert out["heart_attack"]["reason_ko"].endswith("지금 바로 확인이 필요합니다.")
    assert out["peritonitis"]["reason_ko"].endswith("빠른 진료가 필요합니다.")


def test_reason_texts_from_the_review():
    out = {r["disease_id"]: r["reason_ko"] for r in read(DATA / "mappings/caution.csv")}
    assert "시간이 지날수록 심장 근육이 손상될 수 있어" in out["heart_attack"]
    assert "뇌압이 올라가거나 뇌가 손상될 수 있어" in out["intracerebral_hemorrhage"]
    assert "대동맥이 찢어지거나 파열될 수 있어" in out["thoracic_aortic_aneurysm"]
    levels = {r["disease_id"]: r["caution_level"] for r in read(DATA / "mappings/caution.csv")}
    assert levels["allergy"] == "urgent"  # only with its condition symptoms: anaphylaxis


def test_no_draft_text_ships():
    """Texts the screen shows must be reviewed (review 2026-12-30). Do not merge before this passes."""
    texts = json.loads((DATA / "mappings/caution_guidance.json").read_text(encoding="utf-8"))
    drafts = [
        f"{group}.{key}"
        for group in ("common", "guidance", "conditions")
        for key, t in texts.get(group, {}).items()
        if isinstance(t, dict) and t.get("review_status") != "reviewed"
    ]
    assert drafts == []


def test_unknown_reason_fails():
    with pytest.raises(SystemExit, match="no Korean text"):
        bc.rows([reviewed(caution_reason="??")] + [
            reviewed(disease=d) for d in bc.V11_ALIASES.values()
        ])  # fmt: skip


def test_committed_caution_csv_matches_and_its_keys_resolve():
    expected = bc.rows(read(DATA / "v12/disease_department_reviewed.csv"))
    assert read(DATA / "mappings/caution.csv") == expected
    v11 = {r["disease_id"] for r in read(DATA / "mappings/disease_department.csv")}
    assert set(bc.V11_ALIASES) <= v11
    symptoms = {r["symptom_id"] for r in read(DATA / "v12/symptoms_draft.csv")}
    texts = json.loads((DATA / "mappings/caution_guidance.json").read_text(encoding="utf-8"))
    for r in expected:
        assert set(filter(None, r["condition_symptoms"].split("|"))) <= symptoms
        if r["guidance"]:
            g = texts["guidance"][r["guidance"]]
            assert g["steps_ko"] and g["go_er_ko"] and g["review_status"] == "reviewed"
        assert "진단" not in r["reason_ko"] + r["advice_ko"]
    assert texts["common"]["caution"]["body_ko"] and texts["common"]["name_notice"]["body_ko"]


def test_each_caution_level_has_its_common_text():
    rows = read(DATA / "mappings/caution.csv")
    assert {r["caution_level"] for r in rows} == {"urgent", "soon"}
    texts = json.loads((DATA / "mappings/caution_guidance.json").read_text(encoding="utf-8"))
    for key in ("caution", "caution_urgent"):  # soon, urgent (urgent wins when both are on)
        assert texts["common"][key]["title_ko"] and texts["common"][key]["body_ko"]
