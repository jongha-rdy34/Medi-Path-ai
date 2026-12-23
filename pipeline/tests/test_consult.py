"""T54 daily consult batch: extraction window, aggregates, error analysis, report, lake layout.
Rows are fictional (same shapes as backend triage.models.ConsultLog / ConsultFeedback)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime

import pytest

from consult import aggregate, extract, report


def _consult(
    i,
    dept="01",
    disease="common_cold",
    emergency=False,
    region="11680",
    ms=800,
    symptoms=None,
    source="simulated",
):
    return {
        "id": i,
        "hour_bucket": "2026-12-10T03:00:00+00:00",
        "symptoms": symptoms
        or [{"symptom_id": "cough", "evidence": "기침이 나요"}, {"symptom_id": "runny_nose"}],
        "top3": [{"disease_id": disease, "likelihood": "high"}],
        "department_code": dept,
        "is_emergency": emergency,
        "llm_model": "gemini-x",
        "response_ms": ms,
        "turns": 1,
        "region_code": region,
        "source": source,
    }


@pytest.fixture
def consults():
    rows = [_consult(i, region="11680", ms=100 * (i + 1)) for i in range(6)]
    rows += [_consult(10 + i, dept="10", disease="migraine", region="11650") for i in range(3)]
    rows.append(_consult(20, dept="00", disease="heart_attack", emergency=True, region=""))
    rows.append(
        _consult(
            21,
            symptoms=[{"symptom_id": "high_fever", "evidence": "열이 나요"}],
            disease="pneumonia",
        )
    )
    rows.append(_consult(22, symptoms=[{"symptom_id": "mild_fever", "evidence": "열이 나요"}]))
    return rows


@pytest.fixture
def feedback(consults):
    by_id = {c["id"]: c for c in consults}

    def fb(cid, rating, visited="", opinion=""):
        c = by_id[cid]
        return {
            "consult_id": cid,
            "rating": rating,
            "visited_department_code": visited,
            "opinion_masked": opinion,
            "source": "simulated",
            "symptoms": c["symptoms"],
            "department_code": c["department_code"],
            "top3": c["top3"],
        }

    return [
        fb(0, 5),
        fb(1, 4, visited="01"),
        fb(2, 1, opinion="결과가 느리게 나와요"),
        fb(21, 2, opinion="버튼이 잘 안 눌려요 [전화번호]로 연락 주세요"),
        fb(22, 1),
        fb(10, 3, opinion="좋아요 편해요"),
    ]


# --- extraction window -------------------------------------------------------------------------


def test_kst_day_window_in_utc():
    start, end = extract.day_window(date(2026, 12, 10))
    assert start == datetime(2026, 12, 9, 15, tzinfo=UTC)
    assert end == datetime(2026, 12, 10, 15, tzinfo=UTC)


def test_fetch_reads_only_that_kst_day_and_never_selects_text(tmp_path):
    db = sqlite3.connect(tmp_path / "t.db")
    db.executescript(
        """
        create table consult_log (id integer primary key, hour_bucket text, session_hash text,
          symptoms text, top3 text, department_code text, is_emergency bool, llm_model text,
          response_ms int, turns int, region_code text, source text);
        create table consult_feedback (id integer primary key, consult_log_id int, rating int,
          visited_department_code text, opinion_masked text, hour_bucket text, source text);
        create table consented_text (id integer primary key, consult_log_id int,
          text_masked text, hour_bucket text, expires_at text);
        """
    )
    row = "insert into consult_log values (?,?,?,?,?,?,?,?,?,?,?,?)"
    sym = '[{"symptom_id": "cough", "evidence": "기침"}]'
    for i, hb in enumerate(
        ["2026-12-09 14:00:00", "2026-12-09 15:00:00", "2026-12-10 14:00:00", "2026-12-10 15:00:00"]
    ):
        db.execute(row, (i, hb, f"h{i}", sym, "[]", "01", 0, "m", 10, 1, "11680", "live"))
    db.execute(
        "insert into consult_feedback values (1, 1, 2, '', '', '2026-12-10 01:00:00', 'live')"
    )
    db.execute(
        "insert into consented_text values (1, 1, '머리가 [전화번호]', "
        "'2026-12-10 01:00:00', '2027-01-09 01:00:00')"
    )
    db.commit()

    got = extract.fetch(db, date(2026, 12, 10))

    assert [c["id"] for c in got["consults"]] == [1, 2]
    assert got["consults"][0]["symptoms"] == [{"symptom_id": "cough", "evidence": "기침"}]
    assert "session_hash" not in got["consults"][0]
    assert got["feedback"][0]["rating"] == 2
    assert got["feedback"][0]["symptoms"][0]["symptom_id"] == "cough"
    assert got["consented"] == [
        {"consult_id": 1, "text_masked": "머리가 [전화번호]", "symptom_ids": ["cough"]}
    ]


# --- aggregates (Spark local) ------------------------------------------------------------------


def test_daily_stats(spark, consults, feedback):
    stats = aggregate.daily_stats(spark, consults, feedback)

    assert stats["total"] == 12
    assert stats["by_source"] == {"simulated": 12}
    assert stats["department"][0] == {"key": "01", "count": 8, "ratio": 0.6667}
    assert stats["disease"][0]["key"] == "common_cold"
    assert {k: stats["emergency"][k] for k in ("count", "ratio")} == {"count": 1, "ratio": 0.0833}
    assert stats["top_symptoms"][0] == {"key": "cough", "count": 10}
    assert stats["feedback"]["count"] == 6
    assert stats["feedback"]["ratio"] == 0.5
    assert stats["feedback"]["ratings"] == {1: 2, 2: 1, 3: 1, 4: 1, 5: 1}
    assert stats["feedback"]["not_helpful"] == 3 and stats["feedback"]["helpful"] == 2
    assert stats["response_ms"] == {"p50": 600, "p95": 800}  # nearest rank


def test_region_counts_under_five_are_masked(spark, consults):
    regions = {r["key"]: r["count"] for r in aggregate.daily_stats(spark, consults, [])["region"]}

    assert regions["11680"] == 8
    assert regions["11650"] == "<5"
    assert regions["(미수집)"] == "<5"


def test_error_analysis_uses_only_not_helpful(spark, feedback):
    errors = aggregate.error_analysis(spark, feedback)

    top = {r["symptom_id"]: r["expressions"] for r in errors["not_helpful_evidence"]}
    assert top["cough"] == [{"evidence": "기침이 나요", "count": 1}]  # rating 1 only, not 5/4/3
    assert set(top) == {"cough", "high_fever", "mild_fever"}
    assert errors["same_expression"] == [
        {"evidence": "열이 나요", "symptom_ids": ["high_fever", "mild_fever"], "count": 2}
    ]


def test_same_expression_ignores_spacing_but_needs_two_ids(spark, consults):
    fb = [
        {"rating": 1, "symptoms": [{"symptom_id": "nausea", "evidence": "속이 메스꺼워요"}]},
        {"rating": 2, "symptoms": [{"symptom_id": "vomiting", "evidence": "속이메스꺼워요"}]},
        {"rating": 1, "symptoms": [{"symptom_id": "cough", "evidence": "기침"}]},
    ]
    same = aggregate.error_analysis(spark, fb)["same_expression"]

    assert [r["symptom_ids"] for r in same] == [["nausea", "vomiting"]]


def test_missed_symptom_candidates_from_consented_text():
    vocab = {"headache": ["두통", "머리가 아프"], "cough": ["기침"], "itching": ["가렵다"]}
    rows = [
        {
            "consult_id": 1,
            "text_masked": "기침이 나고 머리가 아프고 좀 가렵고",
            "symptom_ids": ["cough"],
        },
        {"consult_id": 2, "text_masked": "기침만 나요", "symptom_ids": ["cough"]},
    ]

    got = aggregate.missed_candidates(rows, vocab)

    assert got == [
        {"consult_id": 1, "symptom_id": "headache", "matched": "머리가 아프"},
        {"consult_id": 1, "symptom_id": "itching", "matched": "가렵"},
    ]


def test_opinion_types_and_keywords():
    got = aggregate.opinion_stats(
        ["결과가 느리게 나와요", "버튼이 잘 안 눌려요 [전화번호]", "좋아요 편해요", ""]
    )

    assert got["count"] == 3
    assert got["types"] == {"속도": 1, "사용성·화면": 1, "칭찬": 1}
    words = {k["key"] for k in got["keywords"]}
    assert "[전화번호]" not in words and "버튼이" in words


def test_keyword_counts_once_per_opinion():
    # v1.1.1: one opinion that repeats a word was the top keyword of the day.
    got = aggregate.opinion_stats(["답답해 답답해 답답해", "화면이 답답해", "느려요"])

    counts = {k["key"]: k["count"] for k in got["keywords"]}
    assert counts["답답해"] == 2


def test_opinion_types_cover_common_endings():
    texts = {
        "질문 선택지가 더 많았으면 좋겠어요": "기능 요청",
        "병원 지도가 안 떠요": "오류",
        "진료과 설명이 이해하기 쉬웠어요": "칭찬",
        "로딩이 오래 걸려요": "속도",
        "다시 연락받고 싶어요 [전화번호]": "기타",
    }
    assert {t: aggregate.opinion_type(t) for t in texts} == texts


def test_vocab_from_symptoms_csv_strips_verb_endings():
    vocab = aggregate.load_vocab()

    assert "가렵" in vocab["itching"]  # synonyms_ko "가렵다"
    assert "가려움" in vocab["itching"]


def test_noun_forms_match_conjugated_text():
    rows = [{"consult_id": 1, "text_masked": "머리가 아프고 속이 메스꺼워요", "symptom_ids": []}]
    vocab = {"headache": ["두통", "머리가 아픔"], "nausea": ["메스꺼움"], "cough": ["기침"]}

    got = {r["symptom_id"]: r["matched"] for r in aggregate.missed_candidates(rows, vocab)}

    assert got == {"headache": "머리가 아프", "nausea": "메스꺼"}


# --- report ------------------------------------------------------------------------------------


def test_no_symptom_consults_are_counted(spark, consults, feedback):
    # v1.1.1: consults that ended with no symptom (가정의학과 result) were 17 of 96 on 12/22.
    rows = consults + [_consult(30 + i, dept="23", disease="") for i in range(3)]
    for r in rows[-3:]:
        r["symptoms"], r["top3"] = [], []
    stats = aggregate.daily_stats(spark, rows, feedback)

    assert stats["no_symptom"] == {"count": 3, "ratio": 0.2}
    md = report.render(
        date(2026, 12, 10),
        stats,
        aggregate.error_analysis(spark, feedback),
        aggregate.opinion_stats([]),
        review_count=0,
        names={"departments": {}, "diseases": {}, "symptoms": {}},
    )
    assert "| 증상 0개로 끝난 상담 | 3건, 20.0% |" in md


def test_report_markdown(spark, consults, feedback):
    stats = aggregate.daily_stats(spark, consults, feedback)
    errors = aggregate.error_analysis(spark, feedback)
    md = report.render(
        date(2026, 12, 10),
        stats,
        errors,
        aggregate.opinion_stats(["좋아요"]),
        review_count=2,
        names={"departments": {"01": "내과"}, "diseases": {}, "symptoms": {"cough": "기침"}},
    )

    assert md.startswith("# 상담 기록 일일 리포트 2026-12-10")
    assert "| 내과 (01) | 8 | 66.7% |" in md
    assert "<5" in md
    assert "열이 나요" in md
    assert "사람 검토 목록 2건" in md
    assert "진단" not in md.replace("의학적 진단이 아니", "")


# --- lake (Spark -> Parquet, date partitions) --------------------------------------------------


def test_write_partition_and_overwrite_same_day(spark, tmp_path, consults):
    from consult import lake

    base = f"file://{tmp_path}"
    lake.write_rows(spark, base, "consult", date(2026, 12, 10), consults)
    lake.write_rows(spark, base, "consult", date(2026, 12, 10), consults[:2])  # rerun
    lake.write_rows(spark, base, "consult", date(2026, 12, 9), consults[:1])

    assert lake.partitions(spark, base, "consult") == ["2026-12-09", "2026-12-10"]
    back = spark.read.parquet(f"{base}/consult/dt=2026-12-10").collect()
    assert len(back) == 2
    assert back[0]["symptoms"][0]["symptom_id"] == "cough"


def test_text_file_and_retention(spark, tmp_path):
    from consult import lake

    base = f"file://{tmp_path}"
    lake.write_text(spark, f"{base}/reports/dt=2026-12-10/report.md", "# 안녕")
    for d in (date(2026, 11, 1), date(2026, 12, 10)):
        lake.write_rows(spark, base, "review", d, [{"consult_id": 1, "symptom_id": "x"}])

    assert (tmp_path / "reports/dt=2026-12-10/report.md").read_text(encoding="utf-8") == "# 안녕"
    removed = lake.drop_older(spark, base, "review", keep_days=30, today=date(2026, 12, 11))
    assert removed == ["2026-11-01"]
    assert lake.partitions(spark, base, "review") == ["2026-12-10"]


def test_empty_day_writes_nothing_and_reports_zero(spark, tmp_path):
    from consult import lake

    lake.write_rows(spark, f"file://{tmp_path}", "consult", date(2026, 12, 10), [])
    stats = aggregate.daily_stats(spark, [], [])

    assert lake.partitions(spark, f"file://{tmp_path}", "consult") == []
    assert stats["total"] == 0 and stats["response_ms"] == {"p50": None, "p95": None}
