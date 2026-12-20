"""Nearby emergency rooms (contract 0.8.x, searchEmergencyRooms).

Two sources:
- The `emergency_rooms` table, filled by Producer -> Kafka -> Flink (pipeline/). When it has rows,
  a request never calls the public API.
- When the table is empty (production runs no Kafka/Flink, #73): the public ER API for the user's
  시도, asked directly (emergency.fetch_region) and cached for 5 minutes per 시도, with a daily cap
  under the 1,000 calls/day quota of each operation. The 시도, not the 시군구: the same two calls,
  and a 10 km radius that crosses a 구 boundary still finds the ERs next door.

Coordinates are only used for the region lookup and the distance; they are not stored, logged or
put in a cache key.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.core.cache import cache
from django.db.models import Max
from django.utils import timezone as dj_tz

from hospitals import emergency, kakao
from hospitals.http import SourceUnavailable
from hospitals.models import EmergencyRoom

KST = timezone(timedelta(hours=9))
log = logging.getLogger(__name__)
NOTICE = "가용 병상은 실시간과 다를 수 있으니 방문 전에 전화로 확인하세요. 위급하면 바로 119에 연락하세요."
# Collection interval per 시도 (pipeline/kafka/er_producer.py uses the same numbers, #30; 624 calls
# a day under the 1,000/day quota). Data older than twice the interval is reported as stale.
FAST_SIDO = {"서울특별시": 10, "경기도": 10}
DEFAULT_INTERVAL_MIN = 60


# Live fallback (#73).
LIVE_TTL = timedelta(minutes=5)
LIVE_KEEP_SECONDS = 24 * 3600  # an old copy answers (stale) when the API fails or the cap is hit
LIVE_DAILY_CAP = 400  # fetches a day; each is 1 beds + 1 list call, so 400 of each 1,000/day quota
# The ER API answers 0 rows for the full name of the merged 시도 (live check 2026-12-20).
ER_QUERY_NAME = {"전남광주통합특별시": "전남"}
KOREA = (32.5, 39.5, 124.0, 132.5)  # lat min, lat max, lng min, lng max


class NoData(Exception):
    """Nothing collected and the public API cannot answer."""


@dataclass(frozen=True)
class Query:
    lat: float
    lng: float
    radius: int = 10000
    limit: int = 10


def now() -> datetime:
    return dj_tz.now()


def bed_status(available: int | None) -> str:
    if available is None:
        return "unknown"
    if available > 0:
        return "available"
    return "full" if available == 0 else "overcrowded"


def interval_min(sido: str) -> int:
    return FAST_SIDO.get(sido, DEFAULT_INTERVAL_MIN)


def _distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)))


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(KST).isoformat() if dt else None


def _item(er: EmergencyRoom, distance: int) -> dict:
    return {
        "emergency_room_id": er.hpid,
        "name": er.name,
        "level": er.level,
        "address": er.address,
        "phone": er.phone,
        "er_phone": er.er_phone,
        "location": {"lat": er.lat, "lng": er.lng},
        "distance_m": distance,
        "bed_status": er.bed_status,
        "beds": {
            "available": er.beds_available,
            "total": er.beds_total,
            "pediatric_available": er.pediatric_available,
        },
        "equipment": {
            "ct": er.ct,
            "mri": er.mri,
            "angiography": er.angiography,
            "ventilator": er.ventilator,
        },
        "ambulance": er.ambulance,
        "updated_at": _iso(er.bed_updated_at),
    }


def _live_item(er: dict, distance: int) -> dict:
    return {
        "emergency_room_id": er["hpid"],
        "name": er["name"],
        "level": er["level"],
        "address": er["address"],
        "phone": er["phone"],
        "er_phone": er["er_phone"],
        "location": {"lat": er["lat"], "lng": er["lng"]},
        "distance_m": distance,
        "bed_status": bed_status(er["er_beds_available"]),
        "beds": {
            "available": er["er_beds_available"],
            "total": er["er_beds_total"],
            "pediatric_available": er["pediatric_beds_available"],
        },
        "equipment": dict(er["equipment"]),
        "ambulance": er["ambulance"],
        "updated_at": er["updated_at"],
    }


def _live_rooms(sido: str) -> tuple[list[dict], datetime]:
    """ERs of one 시도 and when they were fetched: cache, else the public API, else an old copy."""
    key = f"er-live:{sido}"
    hit = cache.get(key)  # (fetched_at, rows)
    t = now()
    if hit and t - hit[0] < LIVE_TTL:
        return hit[1], hit[0]

    budget_key = f"er-live-calls:{t.astimezone(KST):%Y%m%d}"
    used = cache.get(budget_key, 0)
    if used >= LIVE_DAILY_CAP:
        log.warning("emergency rooms: daily live cap reached")
        if hit:
            return hit[1], hit[0]
        raise NoData
    cache.set(budget_key, used + 1, 26 * 3600)
    try:
        rows = emergency.fetch_region(ER_QUERY_NAME.get(sido, sido), "")
    except SourceUnavailable as e:
        log.warning("emergency rooms: live source failed (%s, %s)", e.source, e.reason)  # no coords
        if hit:
            return hit[1], hit[0]
        raise NoData from None
    cache.set(key, (t, rows), LIVE_KEEP_SECONDS)
    return rows, t


def _empty(at: datetime) -> dict:
    return {"total": 0, "items": [], "collected_at": _iso(at), "stale": False, "notice": NOTICE}


def _search_live(q: Query) -> dict:
    lat_min, lat_max, lng_min, lng_max = KOREA
    if not (lat_min <= q.lat <= lat_max and lng_min <= q.lng <= lng_max):
        return _empty(now())  # abroad, or the page's (0, 0) probe: no call at all
    try:
        region = kakao.region_of(q.lat, q.lng)
    except SourceUnavailable as e:
        log.warning("emergency rooms: region lookup failed (%s, %s)", e.source, e.reason)
        raise NoData from None
    if region is None:
        return _empty(now())  # sea
    rows, fetched = _live_rooms(region["sido"])
    near = sorted(
        (d, er["hpid"], er)
        for er in rows
        if (d := _distance_m(q.lat, q.lng, er["lat"], er["lng"])) <= q.radius
    )
    return {
        "total": len(near),
        "items": [_live_item(er, d) for d, _, er in near[: q.limit]],
        "collected_at": _iso(fetched),
        "stale": now() - fetched > 2 * LIVE_TTL,
        "notice": NOTICE,
    }


def search(q: Query) -> dict:
    newest = EmergencyRoom.objects.aggregate(m=Max("collected_at"))["m"]
    if newest is None:
        return _search_live(q)
    # Bounding box in the database, exact distance here (a few hundred rows at most).
    dlat = q.radius / 111_320
    dlng = q.radius / (111_320 * max(math.cos(math.radians(q.lat)), 0.01))
    box = EmergencyRoom.objects.filter(
        lat__isnull=False,
        lng__isnull=False,
        lat__range=(q.lat - dlat, q.lat + dlat),
        lng__range=(q.lng - dlng, q.lng + dlng),
    )
    near = []
    for er in box:
        d = _distance_m(q.lat, q.lng, er.lat, er.lng)
        if d <= q.radius:
            near.append((d, er.hpid, er))
    near.sort(key=lambda t: (t[0], t[1]))

    if near:
        collected = max(er.collected_at for _, _, er in near)
        threshold = 2 * max(interval_min(er.sido) for _, _, er in near)
    else:
        collected, threshold = newest, 2 * DEFAULT_INTERVAL_MIN
    return {
        "total": len(near),
        "items": [_item(er, d) for d, _, er in near[: q.limit]],
        "collected_at": _iso(collected),
        "stale": now() - collected > timedelta(minutes=threshold),
        "notice": NOTICE,
    }
