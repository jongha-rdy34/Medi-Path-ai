"""ER producer with fake HTTP and a fake Kafka sender (no network, no broker)."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from kafka import er_producer as p

FIX = Path(__file__).parent / "fixtures"
T0 = datetime(2026, 12, 11, 14, 0, tzinfo=p.KST)


class FakeHttp:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        if self.error:
            return (FIX / self.error).read_bytes()
        return (FIX / ("er_beds.xml" if url == p.BEDS_URL else "er_list.xml")).read_bytes()


@pytest.fixture
def sent():
    return []


def collector(sent, http, now=T0):
    return p.Collector(
        key="test-key", send=lambda t, k, v: sent.append((t, k, v)), get=http, clock=lambda: now
    )


def test_beds_query_is_whole_sido_with_empty_stage2(sent):
    http = FakeHttp()
    collector(sent, http).collect("서울특별시", "beds")

    url, params = http.calls[0]
    assert url == p.BEDS_URL
    assert (params["STAGE1"], params["STAGE2"]) == ("서울특별시", "")
    assert params["serviceKey"] == "test-key"


def test_beds_messages_keep_raw_strings_keyed_by_hpid(sent):
    n = collector(sent, FakeHttp()).collect("서울특별시", "beds")

    assert n == 3
    topic, key, value = sent[0]
    assert (topic, key) == ("er-beds", "E0000001")
    assert value["sido"] == "서울특별시"
    assert value["collected_at"] == "2026-12-11T14:00:00+09:00"
    assert value["hvec"] == "14" and value["hvidate"] == "20261209092700"
    assert set(value) == {"hpid", "sido", "collected_at", *p.BEDS_FIELDS}  # nothing else
    # Empty strings become null; Flink decides what they mean.
    e3 = next(v for _, k, v in sent if k == "E0000003")
    assert e3["hvec"] is None and e3["dutyTel3"] is None


def test_list_messages_carry_coordinates(sent):
    collector(sent, FakeHttp()).collect("서울특별시", "list")

    topic, key, value = sent[0]
    assert topic == "er-list"
    assert (value["wgs84Lat"], value["wgs84Lon"]) == ("37.5000", "127.0300")
    assert value["dutyEmclsName"] == "권역응급의료센터"


def test_error_response_raises_and_sends_nothing(sent):
    with pytest.raises(p.SourceError):
        collector(sent, FakeHttp(error="nmc_error_key.xml")).collect("서울특별시", "beds")
    assert sent == []


def test_calls_are_counted_per_day_and_operation(sent):
    c = collector(sent, FakeHttp())
    c.collect("서울특별시", "beds")
    c.collect("경기도", "beds")
    c.collect("서울특별시", "list")

    assert c.calls == {("2026-12-11", "beds"): 2, ("2026-12-11", "list"): 1}


def test_schedule_lists_first_then_beds_and_respects_intervals():
    s = p.Schedule(start=T0)
    jobs = s.pending(T0)
    assert len(jobs) == 2 * len(p.SIDO)
    assert all(op == "list" for _, op in jobs[: len(p.SIDO)])

    for j in jobs:
        s.done(j, T0)
    assert s.pending(T0 + timedelta(minutes=9)) == []
    ten = s.pending(T0 + timedelta(minutes=10))
    assert sorted(ten) == [("경기도", "beds"), ("서울특별시", "beds")]
    hour = s.pending(T0 + timedelta(minutes=60))
    assert len(hour) == len(p.SIDO)  # all beds, no list yet
    assert ("서울특별시", "list") in s.pending(T0 + timedelta(hours=24))


def test_daily_beds_calls_stay_under_the_quota():
    per_day = sum(24 * 60 * 60 // p.interval(s).seconds for s in p.SIDO)
    assert per_day == 624 < 1000  # 2 x 144 + 14 x 24


def test_failed_job_is_retried_later_not_immediately(sent):
    c = collector(sent, FakeHttp(error="nmc_error_key.xml"))
    s = p.Schedule(start=T0)
    counts = p.run_round(c, s, T0)

    assert all(v is None for v in counts.values())
    assert s.pending(T0 + timedelta(minutes=5)) == []
    assert len(s.pending(T0 + timedelta(minutes=10))) == 2 * len(p.SIDO)


def test_sixteen_current_sido_names():
    assert len(p.SIDO) == len(set(p.SIDO)) == 16
    assert "강원특별자치도" in p.SIDO and "강원도" not in p.SIDO
    assert "전남광주통합특별시" in p.SIDO
    assert "광주광역시" not in p.SIDO and "전라남도" not in p.SIDO


def test_main_without_key_exits(monkeypatch):
    monkeypatch.delenv("DATA_GO_KR_SERVICE_KEY", raising=False)
    assert p.main(["--once", "--dry"]) == 2


def test_jeonnam_gwangju_is_queried_with_the_short_name(sent):
    """광주광역시 and 전라남도 merged into 전남광주통합특별시 on 2026-07-01. Live run 2026-12-20:
    Q0=광주광역시/전라남도 -> 0 rows, Q0=전남 -> 70 rows, all addressed 전남광주통합특별시."""
    sido, query = "전남광주통합특별시", "전남"
    http = FakeHttp()
    c = collector(sent, http)
    c.collect(sido, "list")
    c.collect(sido, "beds")

    assert http.calls[0][1]["Q0"] == query
    assert http.calls[1][1]["STAGE1"] == query
    assert {v["sido"] for t, _, v in sent if t == "er-beds"} == {sido}  # official name


def test_other_sido_are_sent_as_is(sent):
    http = FakeHttp()
    collector(sent, http).collect("전북특별자치도", "list")

    assert http.calls[0][1]["Q0"] == "전북특별자치도"


def test_list_rows_take_sido_from_the_address():
    """The address prefix decides the 시도; the query name is only a fallback (a name query can
    match other regions, e.g. Q0=광주 also returned one 경기도 광주시 hospital)."""
    rows = [
        {"hpid": "G1", "dutyAddr": "전남광주통합특별시 동구 예시로 1"},
        {"hpid": "K1", "dutyAddr": "경기도 광주시 예시로 2"},  # Q0=광주 also matches this
        {"hpid": "X1", "dutyAddr": ""},
    ]
    out = {k: v["sido"] for k, v in p.messages(rows, p.LIST_FIELDS, "전남광주통합특별시", "t")}

    assert out == {"G1": "전남광주통합특별시", "K1": "경기도", "X1": "전남광주통합특별시"}
