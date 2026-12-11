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


# --- v2 (2026-12-10): typo / variant / compound / invalid department names --------------------


def _hira_rows():
    path = Path(__file__).resolve().parents[1] / "mappings" / "aihub_department_to_hira.csv"
    with path.open(encoding="utf-8", newline="") as f:
        return {r["aihub_department"]: r for r in csv.DictReader(f)}


@pytest.mark.parametrize(
    "name, code, kind",
    [
        ("소하청소년과", "11", "typo"),
        ("소아청년과", "11", "typo"),
        ("냐과", "01", "typo"),
        ("가정희학과", "23", "typo"),
        ("비뇨의힉과", "15", "typo"),
        ("심장내과", "01", "variant"),
        ("심혈관내과", "01", "variant"),
        ("간담췌내과", "01", "variant"),
        ("내분비대사과", "01", "variant"),
        ("종양혈액과", "01", "variant"),
        ("정신의학과", "03", "variant"),
        ("신경정신의학과", "03", "variant"),
        ("건강정신의학과", "03", "variant"),
        ("영상진단의학과", "16", "variant"),
        ("방사선과", "16", "variant"),
        ("간담도췌외과", "04", "variant"),
        ("유방내분비외과", "04", "variant"),
        ("소화기내과가정의학과", "01", "compound"),
        ("소아청소년과흉부외과", "11", "compound"),
        ("소아청소년과감염내과", "11", "compound"),
    ],
)
def test_reported_unmapped_names_are_mapped_with_their_kind(name, code, kind):
    row = _hira_rows()[name]

    assert (row["hira_code"], row["kind"]) == (code, kind)
    assert load_hira_map()[name] == code


@pytest.mark.parametrize(
    "name", ["소아정형외과", "소아내분비대사과", "소아정신과", "소아신경과", "신생아과"]
)
def test_child_subspecialties_default_to_pediatrics_pending_review(name):
    row = _hira_rows()[name]

    assert row["hira_code"] == "11" and row["review"] == "check"


@pytest.mark.parametrize(
    "name", ["의학유전학과", "의학유전학", "유전의학과", "의학유전과", "안경", "클라인펠터증후군"]
)
def test_invalid_names_have_no_code_and_are_left_out(name):
    from compare_kaggle import load_invalid_departments

    row = _hira_rows()[name]

    assert row["kind"] == "invalid" and row["hira_code"] == ""
    assert name not in load_hira_map()
    assert name in load_invalid_departments()


def test_every_row_has_a_known_kind():
    kinds = {r["kind"] for r in _hira_rows().values()}

    assert kinds <= {"", "typo", "variant", "compound", "invalid"}


def test_compound_names_are_split_into_known_departments():
    from build_dept_table import split_department

    known = {"소화기내과", "가정의학과", "소아청소년과", "흉부외과", "감염내과", "내과"}

    assert split_department("소화기내과가정의학과", known) == ["소화기내과", "가정의학과"]
    assert split_department("소아청소년과감염내과", known) == ["소아청소년과", "감염내과"]
    assert split_department("소화기내과", known) == ["소화기내과"]  # known name stays whole
    assert split_department("이상한과", known) == ["이상한과"]  # unknown stays whole
    assert split_department("내과이상한과", known) == ["내과이상한과"]  # must split fully


def test_tables_split_compound_names_when_counting(tmp_path):
    d = tmp_path / "a"
    d.mkdir()
    (d / "1.json").write_text(
        json.dumps(answer("위염", "Gastritis", ["소화기내과가정의학과", "소화기내과"])),
        encoding="utf-8",
    )

    dept, _, _ = build_tables(d)

    assert dept[("위염", "Gastritis", "소화기계", "소화기내과")] == 1  # counted once per answer
    assert dept[("위염", "Gastritis", "소화기계", "가정의학과")] == 1
    assert not any(k[3] == "소화기내과가정의학과" for k in dept)


def test_invalid_departments_are_left_out_of_the_comparison_and_unmapped_list(tmp_path):
    counts = tmp_path / "counts.csv"
    counts.write_text(
        "disease_kor,disease_eng,disease_category,department,count\n"
        "편두통,Migraine,신경계,신경과,30\n"
        "편두통,Migraine,신경계,의학유전학과,50\n"
        "편두통,Migraine,신경계,새로운과,3\n",
        encoding="utf-8",
    )
    rows = {r["disease_id"]: r for r in compare(counts)}
    out = tmp_path / "out"
    write_outputs(list(rows.values()), out, counts)

    migraine = rows["migraine"]
    assert migraine["aihub_top_code"] == "02" and migraine["n"] == "33"
    unmapped = (out / "unmapped_aihub_departments.csv").read_text(encoding="utf-8")
    assert "새로운과" in unmapped and "의학유전학과" not in unmapped


def test_small_samples_are_flagged(tmp_path):
    counts = tmp_path / "counts.csv"
    counts.write_text(
        "disease_kor,disease_eng,disease_category,department,count\n"
        "편두통,Migraine,신경계,신경과,19\n"
        "위식도역류질환,Gastroesophageal reflux disease,소화기계,소화기내과,20\n",
        encoding="utf-8",
    )
    rows = compare(counts)
    out = tmp_path / "out"
    write_outputs(rows, out)

    by_id = {r["disease_id"]: r for r in rows}
    assert by_id["migraine"]["small_sample"] == "Y" and by_id["gerd"]["small_sample"] == ""
    summary = (out / "aihub_mapping_check.md").read_text(encoding="utf-8")
    assert "표본 적음(<20)" in summary


@pytest.mark.parametrize(
    "disease_id, aihub_kor",
    [
        ("common_cold", "급성 비인두염"),
        ("gastroenteritis", "위장관염"),
        ("gastroenteritis", "장염"),
        ("hemorrhoids", "치질"),
        ("cervical_spondylosis", "목디스크"),
        ("alcoholic_hepatitis", "알코올성 간질환"),
        ("chronic_cholestasis", "담즙정체"),
        ("hepatitis_a", "급성 A형 간염"),
        ("hepatitis_e", "E형 간염"),
        ("allergy", "알레르기 비염"),
        ("jaundice", "황달"),
    ],
)
def test_aliases_find_differently_named_aihub_diseases(tmp_path, disease_id, aihub_kor):
    counts = tmp_path / "counts.csv"
    counts.write_text(
        f"disease_kor,disease_eng,disease_category,department,count\n{aihub_kor},,기타,내과,5\n",
        encoding="utf-8",
    )

    row = {r["disease_id"]: r for r in compare(counts)}[disease_id]

    assert row["aihub_name"] == aihub_kor


def test_parenthesised_aihub_names_match_without_the_brackets(tmp_path):
    counts = tmp_path / "counts.csv"
    counts.write_text(
        "disease_kor,disease_eng,disease_category,department,count\n"
        "치핵(치질),Hemorrhoids (piles),소화기계,대장항문외과,5\n",
        encoding="utf-8",
    )

    row = {r["disease_id"]: r for r in compare(counts)}["hemorrhoids"]

    assert row["aihub_name"] == "치핵(치질)" and row["aihub_top_code"] == "04"


def test_disease_name_finder_prints_names_and_counts_only(tmp_path):
    from find_disease_names import find_candidates

    counts = tmp_path / "counts.csv"
    counts.write_text(
        "disease_kor,disease_eng,disease_category,department,count\n"
        "급성 비인두염,Acute nasopharyngitis,호흡기계,이비인후과,7\n"
        "급성 비인두염,Acute nasopharyngitis,호흡기계,내과,3\n"
        "편두통,Migraine,신경계,신경과,4\n",
        encoding="utf-8",
    )

    found = find_candidates(counts, ["비인두"])

    assert found == [("비인두", "급성 비인두염", "Acute nasopharyngitis", 10)]
