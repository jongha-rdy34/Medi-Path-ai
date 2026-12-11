"""Nearby emergency rooms from the `emergency_rooms` table (contract 0.6.0, searchEmergencyRooms).

The table is filled by Producer -> Kafka -> Flink (pipeline/), so a request never calls the public
API. Coordinates are only used for the distance here and are not stored or logged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.db.models import Max
from django.utils import timezone as dj_tz

from hospitals.models import EmergencyRoom

KST = timezone(timedelta(hours=9))
NOTICE = "가용 병상은 실시간과 다를 수 있으니 방문 전에 전화로 확인하세요. 위급하면 바로 119에 연락하세요."
# Collection interval per 시도 (pipeline/kafka/er_producer.py uses the same numbers, #30: 648 calls
# a day under the 1,000/day quota). Data older than twice the interval is reported as stale.
FAST_SIDO = {"서울특별시": 10, "경기도": 10}
DEFAULT_INTERVAL_MIN = 60


class NoData(Exception):
    """Nothing has ever been collected."""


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


def search(q: Query) -> dict:
    newest = EmergencyRoom.objects.aggregate(m=Max("collected_at"))["m"]
    if newest is None:
        raise NoData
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
