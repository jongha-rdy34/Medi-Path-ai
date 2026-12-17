"""NMC emergency-room clients (realtime beds + ER list) against fixtures, no real calls."""

import pytest

from hospitals import emergency, http
from hospitals.http import SourceUnavailable
from hospitals.tests.conftest import fixture


@pytest.fixture
def er_http(fake_http, monkeypatch):
    """fake_http sets the keys; this routes the two ER operations to their fixtures."""

    def route(url, params, headers=None, timeout=None):
        fake_http.calls.append({"url": url, "params": {k: str(v) for k, v in params.items()}})
        return fixture("er_beds.xml" if url == emergency.BEDS_URL else "er_list.xml")

    monkeypatch.setattr(http, "get", route)
    return fake_http


def test_beds_sends_stage1_stage2_and_key(er_http):
    emergency.fetch_beds("서울특별시", "강남구")

    call = er_http.calls[0]
    assert call["url"] == emergency.BEDS_URL
    p = call["params"]
    assert (p["STAGE1"], p["STAGE2"], p["serviceKey"]) == ("서울특별시", "강남구", "test-nmc-key")


def test_beds_parse_counts_flags_and_kst_time(er_http):
    beds = {b["hpid"]: b for b in emergency.fetch_beds("서울특별시", "강남구")}

    a = beds["E0000001"]
    assert a["er_beds_available"] == 14
    assert a["er_beds_total"] == 28
    assert a["pediatric_beds_available"] == 3
    assert a["er_phone"] == "02-000-0001"
    assert a["updated_at"] == "2026-12-09T09:27:00+09:00"
    assert a["equipment"] == {"ct": True, "mri": True, "angiography": True, "ventilator": True}
    assert a["ambulance"] is True


def test_beds_keep_negative_count_for_overcrowding(er_http):
    beds = {b["hpid"]: b for b in emergency.fetch_beds("서울특별시", "강남구")}

    assert beds["E0000002"]["er_beds_available"] == -3
    assert beds["E0000002"]["equipment"]["mri"] is False
    assert beds["E0000002"]["ambulance"] is False


def test_beds_missing_values_are_none_not_zero(er_http):
    c = {b["hpid"]: b for b in emergency.fetch_beds("서울특별시", "강남구")}["E0000003"]

    assert c["er_beds_available"] is None
    assert c["er_beds_total"] is None
    assert c["updated_at"] is None
    assert c["er_phone"] is None
    assert c["equipment"]["ct"] is None


def test_er_list_sends_q0_q1_and_parses_coordinates(er_http):
    rooms = emergency.fetch_er_list("서울특별시", "강남구")

    p = er_http.calls[0]["params"]
    assert er_http.calls[0]["url"] == emergency.LIST_URL
    assert (p["Q0"], p["Q1"]) == ("서울특별시", "강남구")
    first = rooms[0]
    assert first["hpid"] == "E0000001"
    assert first["level"] == "권역응급의료센터"
    assert (first["lat"], first["lng"]) == (37.5, 127.03)
    assert first["address"] == "서울특별시 테스트구 가짜로 1"


def test_region_joins_beds_to_list_by_hpid(er_http):
    rooms = {r["hpid"]: r for r in emergency.fetch_region("서울특별시", "강남구")}

    # Only ERs that have coordinates (from the list) are returned.
    assert set(rooms) == {"E0000001", "E0000002", "E0000004"}
    assert rooms["E0000001"]["er_beds_available"] == 14
    assert rooms["E0000001"]["lat"] == 37.5
    # Listed but no realtime row: shown without bed numbers, never as 0.
    assert rooms["E0000004"]["er_beds_available"] is None
    assert rooms["E0000004"]["updated_at"] is None
    # ER phone falls back to the list's ER phone.
    assert rooms["E0000004"]["er_phone"] == "02-000-0004"


@pytest.mark.parametrize("name", ["nmc_error_key.xml", "nmc_error_result.xml"])
def test_error_responses_raise(er_http, monkeypatch, name):
    monkeypatch.setattr(http, "get", lambda *a, **k: fixture(name))
    with pytest.raises(SourceUnavailable):
        emergency.fetch_beds("서울특별시", "강남구")


def test_without_key_raises(er_http, monkeypatch):
    monkeypatch.delenv("DATA_GO_KR_SERVICE_KEY")
    with pytest.raises(SourceUnavailable):
        emergency.fetch_region("서울특별시", "강남구")


# --- recorded real responses (2026-12-09 emergency_live_check --record) ---
def _recorded(monkeypatch, region: str):
    def route(url, params, headers=None, timeout=None):
        op = "beds" if url == emergency.BEDS_URL else "list"
        return fixture(f"recorded/er_{op}_{region}_p1.xml")

    monkeypatch.setattr(http, "get", route)
    monkeypatch.setenv("DATA_GO_KR_SERVICE_KEY", "test-nmc-key")


def test_recorded_gangnam_keeps_ers_without_beds_and_overcrowding(monkeypatch):
    _recorded(monkeypatch, "서울특별시_강남구")
    rooms = emergency.fetch_region("서울특별시", "강남구")

    assert len(rooms) == 5
    with_beds = [r for r in rooms if r["updated_at"]]
    assert len(with_beds) == 2
    assert min(r["er_beds_available"] for r in with_beds) < 0  # 과밀 (hvec=-39)
    assert all(r["er_beds_available"] is None for r in rooms if not r["updated_at"])
    assert all(r["lat"] and r["lng"] and r["level"] for r in rooms)


def test_recorded_whole_sido_with_empty_stage2(monkeypatch):
    """서울 전체를 STAGE2 빈 값으로 한 번에: 수집이 시도 17번이면 됩니다."""
    _recorded(monkeypatch, "서울특별시_none")
    rooms = emergency.fetch_region("서울특별시", "")

    assert len(rooms) == 75
    assert sum(1 for r in rooms if r["updated_at"]) == 49
    assert all(r["updated_at"].endswith("+09:00") for r in rooms if r["updated_at"])


def test_recorded_two_word_sigungu_list_is_empty(monkeypatch):
    """목록 API는 '수원시 장안구'에 0건: 호출하는 쪽이 앞 단어(시)로 바꿔야 합니다."""
    _recorded(monkeypatch, "경기도_수원시_장안구")
    assert emergency.fetch_region("경기도", "수원시 장안구") == []
