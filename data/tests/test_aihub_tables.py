"""AI Hub answer JSON -> aggregated tables -> comparison with our Kaggle mapping (2026-12-09).

Synthetic files follow the documented schema (disease_category, disease_name{kor,eng},
department list, intention, answer{intro,body,conclusion}); no AI Hub data is used here.
"""

import csv
import json
from pathlib import Path

import pytest
from build_dept_table import build_tables, write_tables
from compare_kaggle import compare, load_hira_map, write_outputs


def answer(kor, eng, departments, intention="증상", category="소화기계"):
    return {
        "fileName": "x.json",
        "disease_category": category,
        "disease_name": {"kor": kor, "eng": eng},
        "department": departments,
        "intention": intention,
        "answer": {"intro": "소개", "body": "본문", "conclusion": "결론"},
        "num_of_words": 10,
    }


@pytest.fixture
def answers_dir(tmp_path):
    root = tmp_path / "02.라벨링데이터" / "2.답변" / "소화기계"
    root.mkdir(parents=True)
    files = [
        answer("위식도역류질환", "Gastroesophageal reflux disease", ["소화기내과"]),
        answer("위식도역류질환", "Gastroesophageal reflux disease", ["소화기내과"], "치료"),
        answer("위식도역류질환", "Gastroesophageal reflux disease", ["가정의학과"]),
        answer("편두통", "Migraine", ["신경과"], category="신경계"),
        answer(
            "약물 이상반응", "Adverse drug reaction", ["알레르기내과", "피부과"], category="면역계"
        ),
        answer("약물 이상반응", "Adverse drug reaction", ["알레르기내과"], category="면역계"),
    ]
    for i, f in enumerate(files):
        (root / f"a{i}.json").write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8-sig")
    (root / "broken.json").write_text("{not json", encoding="utf-8")
    return tmp_path / "02.라벨링데이터"


def test_tables_count_departments_and_intentions_and_skip_broken_files(answers_dir):
    dept, intent, stats = build_tables(answers_dir)

    assert (
        dept[("위식도역류질환", "Gastroesophageal reflux disease", "소화기계", "소화기내과")] == 2
    )
    assert (
        dept[("위식도역류질환", "Gastroesophageal reflux disease", "소화기계", "가정의학과")] == 1
    )
    # every listed department counts (first one is also recorded as the primary)
    assert dept[("약물 이상반응", "Adverse drug reaction", "면역계", "피부과")] == 1
    assert intent[("위식도역류질환", "치료")] == 1
    assert stats == {"files": 7, "answers": 6, "skipped": 1}


def test_department_names_are_normalised(tmp_path):
    d = tmp_path / "a"
    d.mkdir()
    (d / "1.json").write_text(
        json.dumps(answer("감기", "Common cold", [" 가정 의학과 "])), encoding="utf-8"
    )

    dept, _, _ = build_tables(d)

    assert ("감기", "Common cold", "소화기계", "가정의학과") in dept


def test_written_tables_hold_counts_only_no_answer_text(answers_dir, tmp_path):
    out = tmp_path / "out"
    write_tables(*build_tables(answers_dir), out)

    text = "".join(p.read_text(encoding="utf-8") for p in out.iterdir())
    assert "본문" not in text and "소개" not in text
    rows = list(
        csv.DictReader((out / "aihub_disease_department_counts.csv").open(encoding="utf-8"))
    )
    assert {"disease_kor", "disease_eng", "disease_category", "department", "count"} <= set(rows[0])


@pytest.fixture
def tables(answers_dir, tmp_path):
    out = tmp_path / "out"
    write_tables(*build_tables(answers_dir), out)
    return out


def test_hira_map_covers_the_known_departments():
    hira = load_hira_map()

    assert hira["소화기내과"] == "01" and hira["순환기내과"] == "01"
    assert hira["일반외과"] == "04" and hira["피부과"] == "14"


def test_compare_matches_by_name_and_alias_and_reports_agreement(tables):
    rows = {r["disease_id"]: r for r in compare(tables / "aihub_disease_department_counts.csv")}

    gerd = rows["gerd"]  # Kaggle label "GERD" matched through the alias list
    assert gerd["aihub_name"] == "위식도역류질환"
    assert gerd["aihub_top_code"] == "01" and gerd["aihub_top_share"] == "0.67"
    assert gerd["agree"] == "Y"

    migraine = rows["migraine"]
    assert migraine["aihub_top_code"] == "02" and migraine["agree"] == "Y"

    drug = rows["drug_reaction"]  # ours 14, AI Hub mostly 알레르기내과 -> 01
    assert drug["aihub_top_code"] == "01" and drug["agree"] == "alt"  # 01 is our alternative

    acne = rows["acne"]  # not in the synthetic data: no match, candidates offered
    assert acne["aihub_name"] == "" and acne["agree"] == "-"


def test_outputs_and_gpt_table_hold_only_aggregates(tables, tmp_path):
    out = tmp_path / "report"
    write_outputs(compare(tables / "aihub_disease_department_counts.csv"), out)

    summary = (out / "aihub_mapping_check.md").read_text(encoding="utf-8")
    gpt = (out / "gpt_crosscheck_table.md").read_text(encoding="utf-8")
    assert "| drug_reaction |" in summary
    # only disagreements, unmatched or low-share rows go to GPT
    assert "약물 이상반응" in gpt and "| migraine |" not in gpt
    assert "본문" not in summary + gpt


def test_every_hira_code_in_the_aihub_map_exists():
    path = Path(__file__).resolve().parents[1] / "mappings" / "departments.csv"
    with path.open(encoding="utf-8") as f:
        codes = {r["code"] for r in csv.DictReader(f)}

    assert set(load_hira_map().values()) <= codes
