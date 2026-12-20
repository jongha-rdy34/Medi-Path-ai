"""GET /api/emergency-rooms when the table is empty (production runs no Kafka/Flink, #73):
the backend asks the public ER API for the 시도 directly, with a 5-minute cache and a daily cap."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.test import Client

from hospitals import emergency, emergency_rooms, kakao
from hospitals.http import SourceUnavailable

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 20, 20, 0, tzinfo=KST)
GANGNAM = {"lat": 37.4979, "lng": 127.0276}


def er(hpid, lat, lng, available=5):
    return {
        "hpid": hpid,
        "name": f"응급실{hpid}",
        "level": "지역응급의료센터",
        "address": f"서울특별시 예시로 {hpid}",
        "phone": "02-000-1000",
        "er_phone": "02-000-0001",
        "lat": lat,
        "lng": lng,
        "er_beds_available": available,
        "er_beds_total": 20 if available is not None else None,
        "pediatric_beds_available": None,
        "equipment": {"ct": True, "mri": None, "angiography": None, "ventilator": None},
        "ambulance": None,
        "updated_at": "2026-12-20T19:55:00+09:00" if available is not None else None,
    }


@pytest.fixture
def live(monkeypatch):
    state = SimpleNamespace(calls=[], clock={"now": NOW}, fail=False)
    state.region = {"sido": "서울특별시", "sigungu": "강남구"}
    rows = {"서울특별시": [er("E1", 37.5000, 127.0300), er("E2", 37.6500, 127.0300, None)]}

    def fetch_region(sido, sigungu):
        state.calls.append((sido, sigungu))
        if state.fail:
            raise SourceUnavailable("nmc", "http_500")
        return rows.get(sido, [])

    monkeypatch.setattr(emergency_rooms, "now", lambda: state.clock["now"])
    monkeypatch.setattr(emergency, "fetch_region", fetch_region)
    monkeypatch.setattr(kakao, "region_of", lambda lat, lng: state.region)
    cache.clear()
    yield state
    cache.clear()


def get(**params):
    return Client().get("/api/emergency-rooms", {**GANGNAM, **params})


@pytest.mark.django_db
def test_empty_table_asks_the_public_api_for_the_sido(live):
    r = get()

    assert r.status_code == 200
    body = r.json()
    assert live.calls == [("서울특별시", "")]
    assert body["total"] == 1  # E2 is ~17 km away, outside the 10 km default
    item = body["items"][0]
    assert item["emergency_room_id"] == "E1"
    assert item["bed_status"] == "available"
    assert item["beds"] == {"available": 5, "total": 20, "pediatric_available": None}
    assert item["equipment"]["ct"] is True
    assert item["updated_at"] == "2026-12-20T19:55:00+09:00"
    assert body["collected_at"] == NOW.isoformat()
    assert body["stale"] is False
    assert "119" in body["notice"]


@pytest.mark.django_db
def test_unknown_beds_stay_null(live):
    body = get(radius=20000).json()

    far = next(i for i in body["items"] if i["emergency_room_id"] == "E2")
    assert far["bed_status"] == "unknown"
    assert far["beds"]["available"] is None


@pytest.mark.django_db
def test_five_minute_cache_per_sido(live):
    get()
    live.clock["now"] = NOW + timedelta(minutes=4)
    body = get().json()
    assert live.calls == [("서울특별시", "")]
    assert body["collected_at"] == NOW.isoformat()

    live.clock["now"] = NOW + timedelta(minutes=6)
    get()
    assert len(live.calls) == 2


@pytest.mark.django_db
def test_jeonnam_gwangju_is_asked_with_the_short_name(live):
    live.region = {"sido": "전남광주통합특별시", "sigungu": "서구"}

    get(lat=35.1601, lng=126.8514)

    assert live.calls == [("전남", "")]


@pytest.mark.django_db
def test_points_outside_korea_answer_empty_without_any_call(live, monkeypatch):
    monkeypatch.setattr(kakao, "region_of", lambda lat, lng: pytest.fail("no Kakao call"))

    r = get(lat=0, lng=0, limit=1)

    assert r.status_code == 200
    assert r.json()["total"] == 0 and r.json()["items"] == []
    assert live.calls == []


@pytest.mark.django_db
def test_sea_points_answer_empty(live):
    live.region = None

    r = get()

    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert live.calls == []


@pytest.mark.django_db
def test_public_api_failure_is_503_or_the_last_copy(live):
    live.fail = True
    r = get()
    assert r.status_code == 503
    assert r.json()["code"] == "emergency_source_unavailable"

    live.fail = False
    get()
    live.fail = True
    live.clock["now"] = NOW + timedelta(minutes=30)
    body = get().json()
    assert body["total"] == 1
    assert body["stale"] is True


@pytest.mark.django_db
def test_kakao_failure_is_503(live, monkeypatch):
    def broken(lat, lng):
        raise SourceUnavailable("kakao", "http_500")

    monkeypatch.setattr(kakao, "region_of", broken)

    assert get().status_code == 503


@pytest.mark.django_db
def test_daily_cap_keeps_the_quota(live, monkeypatch):
    monkeypatch.setattr(emergency_rooms, "LIVE_DAILY_CAP", 2)
    for minute in (0, 6, 12, 18):
        live.clock["now"] = NOW + timedelta(minutes=minute)
        r = get()
    assert len(live.calls) == 2
    assert r.status_code == 200
    assert r.json()["stale"] is True  # the last copy, older than 10 minutes

    live.region = {"sido": "부산광역시", "sigungu": "해운대구"}
    assert get(lat=35.16, lng=129.16).status_code == 503  # nothing cached for 부산
    assert len(live.calls) == 2


@pytest.mark.django_db
def test_table_rows_win_over_the_live_api(live):
    from hospitals.tests.test_emergency_api import room

    room("T1", 37.5000, 127.0300, collected=NOW)

    body = get().json()

    assert live.calls == []
    assert body["items"][0]["emergency_room_id"] == "T1"


@pytest.mark.django_db
def test_coordinates_are_not_logged(live, caplog):
    live.fail = True
    get()

    assert "37.4979" not in caplog.text and "127.0276" not in caplog.text
