"""GET /api/emergency-rooms (contract 0.8.x, searchEmergencyRooms). Reads the table the
Producer -> Kafka -> Flink stream fills; no public API call per request. The empty-table fallback
(direct public API, #73) is in test_emergency_live.py."""

from datetime import datetime, timedelta, timezone

import pytest
from django.test import Client

from hospitals import emergency_rooms
from hospitals.models import EmergencyRoom

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 11, 14, 20, tzinfo=KST)
GANGNAM = {"lat": 37.4979, "lng": 127.0276}


def room(hpid, lat, lng, *, sido="서울특별시", available=5, collected=NOW, **kw):
    defaults = {
        "name": f"응급실{hpid}",
        "level": "지역응급의료센터",
        "address": f"{sido} 예시로 {hpid}",
        "phone": "02-000-1000",
        "er_phone": "02-000-0001",
        "beds_available": available,
        "beds_total": 20 if available is not None else None,
        "pediatric_available": None,
        "bed_status": emergency_rooms.bed_status(available),
        "ct": True,
        "mri": None,
        "angiography": None,
        "ventilator": None,
        "ambulance": None,
        "bed_updated_at": collected - timedelta(minutes=5) if available is not None else None,
        "collected_at": collected,
    }
    defaults.update(kw)
    return EmergencyRoom.objects.create(hpid=hpid, sido=sido, lat=lat, lng=lng, **defaults)


@pytest.fixture
def now(monkeypatch):
    monkeypatch.setattr(emergency_rooms, "now", lambda: NOW)
    return NOW


def get(**params):
    return Client().get("/api/emergency-rooms", {**GANGNAM, **params})


@pytest.mark.parametrize(
    ("available", "status"),
    [(14, "available"), (1, "available"), (0, "full"), (-3, "overcrowded"), (None, "unknown")],
)
def test_bed_status(available, status):
    assert emergency_rooms.bed_status(available) == status


@pytest.mark.django_db
def test_nearest_first_within_radius_with_contract_fields(now):
    room("E2", 37.5100, 127.0400, available=-3)  # ~1.8 km
    room("E1", 37.5000, 127.0300)  # ~0.3 km
    room("E9", 37.9000, 127.5000)  # ~60 km, outside 10 km

    r = get()

    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert [i["emergency_room_id"] for i in body["items"]] == ["E1", "E2"]
    first = body["items"][0]
    assert set(first) == {
        "emergency_room_id", "name", "level", "address", "phone", "er_phone", "location",
        "distance_m", "bed_status", "beds", "equipment", "ambulance", "updated_at",
    }  # fmt: skip
    assert 0 < first["distance_m"] < 1000
    assert first["location"] == {"lat": 37.5, "lng": 127.03}
    assert first["beds"] == {"available": 5, "total": 20, "pediatric_available": None}
    assert first["equipment"] == {"ct": True, "mri": None, "angiography": None, "ventilator": None}
    assert first["updated_at"] == "2026-12-11T14:15:00+09:00"
    assert body["items"][1]["bed_status"] == "overcrowded"
    assert body["collected_at"] == "2026-12-11T14:20:00+09:00"
    assert body["stale"] is False
    assert "119" in body["notice"] and "방문 전" in body["notice"]


@pytest.mark.django_db
def test_unknown_beds_stay_null_never_zero(now):
    room("E4", 37.5000, 127.0300, available=None)

    item = get().json()["items"][0]

    assert item["bed_status"] == "unknown"
    assert item["beds"]["available"] is None
    assert item["updated_at"] is None


@pytest.mark.django_db
def test_limit_and_total(now):
    for i in range(5):
        room(f"E{i}", 37.4979 + i * 0.001, 127.0276)

    body = get(limit=2).json()

    assert body["total"] == 5
    assert len(body["items"]) == 2


@pytest.mark.django_db
def test_rows_without_coordinates_are_skipped(now):
    room("E1", 37.5000, 127.0300)
    room("E5", None, None)

    assert [i["emergency_room_id"] for i in get().json()["items"]] == ["E1"]


@pytest.mark.django_db
def test_none_nearby_is_empty_list_not_error(now):
    room("E9", 35.1, 129.0, sido="부산광역시")

    r = get()

    assert r.status_code == 200
    assert r.json()["items"] == []
    assert r.json()["total"] == 0


@pytest.mark.django_db
def test_stale_when_older_than_twice_the_interval(now):
    # 서울 is collected every 10 minutes, so 21 minutes old is stale.
    room("E1", 37.5000, 127.0300, collected=NOW - timedelta(minutes=21))

    body = get().json()

    assert body["stale"] is True
    assert body["collected_at"] == "2026-12-11T13:59:00+09:00"


@pytest.mark.django_db
def test_other_provinces_use_the_60_minute_interval(now):
    room("E7", 37.8813, 127.7298, sido="강원특별자치도", collected=NOW - timedelta(minutes=90))

    body = Client().get("/api/emergency-rooms", {"lat": 37.8813, "lng": 127.7298}).json()

    assert body["stale"] is False


@pytest.mark.django_db
def test_nothing_collected_and_no_live_source_is_503(now, monkeypatch):
    from hospitals import kakao
    from hospitals.http import SourceUnavailable

    def down(lat, lng):
        raise SourceUnavailable("kakao", "http_500")

    monkeypatch.setattr(kakao, "region_of", down)

    r = get()

    assert r.status_code == 503
    assert r.json()["code"] == "emergency_source_unavailable"
    assert "119" in r.json()["message"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [{"lat": 91}, {"lng": "x"}, {"radius": 500}, {"radius": 60000}, {"limit": 0}, {"limit": 51}],
)
def test_invalid_params_are_422(now, params):
    room("E1", 37.5000, 127.0300)

    r = get(**params)

    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


@pytest.mark.django_db
def test_coordinates_are_not_logged(now, caplog):
    room("E1", 37.5000, 127.0300)

    get()

    assert "37.4979" not in caplog.text and "127.0276" not in caplog.text
