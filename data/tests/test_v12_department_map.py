"""v1.2 department mapping draft from HIRA disease statistics."""

from __future__ import annotations

import csv
from pathlib import Path

import build_department_map as dm
import pytest

V12 = Path(__file__).resolve().parents[1] / "v12"
HEADER = (
    "진료년도,표시과목,주상병코드,환자수,명세서청구건수,입내원일수,보험자부담금,요양급여비용총액"
)


def write_hira(path: Path, rows: list[str], header: str = HEADER) -> Path:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="cp949")
    return path


DEPTS = {"내과": "01", "피부과": "14", "일반의": "00", "치과": "49", "응급의학과": "24", "한방": ""}


def test_patients_are_summed_by_department_code_across_files(tmp_path):
    clinic = write_hira(
        tmp_path / "c.csv",
        ["2025,내과,K29,100 ,1,1,1,1", "2025,피부과,L70,50 ,1,1,1,1", "2025,한방,K29,9 ,1,1,1,1"],
    )
    hospital = write_hira(
        tmp_path / "h.csv",
        ["2025,내과,K29,20 ,1,1,1,1", "2025,응급의학과,K29,5 ,1,1,1,1"],
        header=HEADER.replace("표시과목", "진료과목"),
    )
    counts = dm.load_counts([clinic, hospital], DEPTS)
    assert counts["K29"] == {"01": 120, "24": 5}
    assert counts["L70"] == {"14": 50}


def test_unknown_hira_department_is_an_error(tmp_path):
    clinic = write_hira(tmp_path / "c.csv", ["2025,새과목,K29,1 ,1,1,1,1"])
    with pytest.raises(ValueError, match="새과목"):
        dm.load_counts([clinic], DEPTS)


def test_shares_pick_primary_and_up_to_two_alternatives_from_eligible_departments():
    counts = {
        "K29": {"01": 600, "00": 900, "23": 200, "11": 150, "16": 500},
        "K30": {"01": 50},
    }
    out = dm.assign(["K29", "K30"], counts)
    # 00 (일반의) and 16 (영상의학과) are not departments we guide to.
    assert out["department_code"] == "01"
    assert out["alt_department_codes"] == "23|11"
    assert out["patients"] == 1000
    assert out["shares"] == "01:65%|23:20%|11:15%"


def test_alternatives_need_the_minimum_share():
    out = dm.assign(["X00"], {"X00": {"14": 90, "01": 10}})
    assert out["department_code"] == "14"
    assert out["alt_department_codes"] == ""


def test_flags_for_weak_or_missing_evidence():
    assert dm.assign(["Z99"], {})["flag"] == "no_hira_rows"
    few = dm.assign(["A00"], {"A00": {"01": 30}})
    assert "few_patients" in few["flag"]
    split = dm.assign(["B00"], {"B00": {"01": 3500, "14": 3000, "23": 3500}})
    assert "top_share_below_40" in split["flag"]


def test_committed_tables_cover_every_kept_disease_once():
    kept = [r["disease"] for r in csv.DictReader((V12 / "diseases_kept.csv").open())]
    mapped = [r["disease"] for r in dm.read_csv(dm.KCD_MAP)]
    assert sorted(mapped) == sorted(kept)
    for r in dm.read_csv(dm.KCD_MAP):
        codes = r["kcd3"].split("|")
        assert codes and all(dm.KCD3.match(c) for c in codes), r
        assert r["name_ko"].strip(), r


def test_committed_department_names_use_known_codes():
    known = {r["code"] for r in dm.read_csv(dm.DEPARTMENTS)}
    for r in dm.read_csv(dm.HIRA_MAP):
        assert r["department_code"] in known | {""}, r
