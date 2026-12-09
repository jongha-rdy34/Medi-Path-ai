"""국립중앙의료원 전국 응급의료기관 정보 조회 서비스: 실시간 가용병상 + 응급의료기관 목록.

Spec: 공공데이터포털 참고문서 「응급의료기관 정보 조회 서비스」 활용가이드 6.0 (2026-08-27).
- 1. getEmrrmRltmUsefulSckbdInfoInqire (실시간 가용병상): STAGE1 시도, STAGE2 시군구 (둘 다 필수).
  Response has hvec (응급실 일반 가용 병상, can be negative = 과밀), hvs01 (응급실 기준 병상),
  hv28 (소아), hvctayn/hvmriayn/hvangioayn/hvventiayn, hvamyn (구급차), hvidate (입력일시),
  dutyTel3 (응급실 전화). **No coordinates.**
- 3. getEgytListInfoInqire (응급의료기관 목록): Q0 시도, Q1 시군구. Has wgs84Lat/wgs84Lon,
  dutyEmclsName (권역/지역응급의료센터, 지역응급의료기관), dutyAddr.
So a region = list (coordinates) LEFT JOIN beds on hpid. Same XML envelope and Decoding key as
nmc.py. Coordinates here are the hospitals' public locations, never the user's.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from hospitals import http, nmc

BASE = "https://apis.data.go.kr/B552657/ErmctInfoInqireService"
BEDS_URL = f"{BASE}/getEmrrmRltmUsefulSckbdInfoInqire"
LIST_URL = f"{BASE}/getEgytListInfoInqire"
PAGE_SIZE = 100  # a 시군구 has a handful of ERs; the loop still reads every page
MAX_PAGES = 10
KST = timezone(timedelta(hours=9))
EQUIPMENT = {"ct": "hvctayn", "mri": "hvmriayn", "angiography": "hvangioayn",
             "ventilator": "hvventiayn"}  # fmt: skip


def _all_pages(url: str, params: dict) -> list[dict]:
    items: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        page_items, total = nmc._parse(
            http.get(url, {**params, "pageNo": page, "numOfRows": PAGE_SIZE})
        )
        items.extend(page_items)
        if not page_items or len(items) >= total:
            break
    return items


def _int(value: str | None) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _yn(value: str | None) -> bool | None:
    """'Y' -> True, any N-variant ('N', 'N1' seen in the guide) -> False, missing -> None."""
    if not value:
        return None
    return value.upper() == "Y"


def _kst(value: str | None) -> str | None:
    """hvidate 'YYYYMMDDHHMMSS' (KST) -> ISO 8601 with +09:00."""
    try:
        return datetime.strptime(value or "", "%Y%m%d%H%M%S").replace(tzinfo=KST).isoformat()
    except ValueError:
        return None


def fetch_beds(sido: str, sigungu: str) -> list[dict]:
    """Realtime available beds for every ER in one 시도/시군구.

    Live check 2026-12-09: an empty STAGE2 returns the whole 시도 (서울 49, 경기 72 rows,
    ~120 ms), although the guide marks it required. 세종 only works that way.
    """
    rows = _all_pages(BEDS_URL, {"serviceKey": nmc._key(), "STAGE1": sido, "STAGE2": sigungu})
    return [
        {
            "hpid": r.get("hpid", ""),
            "name": r.get("dutyName", ""),
            "er_phone": r.get("dutyTel3") or None,
            "er_beds_available": _int(r.get("hvec")),
            "er_beds_total": _int(r.get("hvs01")),
            "pediatric_beds_available": _int(r.get("hv28")),
            "equipment": {k: _yn(r.get(tag)) for k, tag in EQUIPMENT.items()},
            "ambulance": _yn(r.get("hvamyn")),
            "updated_at": _kst(r.get("hvidate")),
        }
        for r in rows
        if r.get("hpid")
    ]


def fetch_er_list(sido: str, sigungu: str | None) -> list[dict]:
    """Emergency institutions (with coordinates) in one 시도/시군구."""
    params = {"serviceKey": nmc._key(), "Q0": sido}
    if sigungu:
        params["Q1"] = sigungu
    return [
        {
            "hpid": r["hpid"],
            "name": r.get("dutyName", ""),
            "level": r.get("dutyEmclsName") or None,
            "address": r.get("dutyAddr", ""),
            "phone": r.get("dutyTel1") or None,
            "er_phone": r.get("dutyTel3") or None,
            "lat": _float(r.get("wgs84Lat")),
            "lng": _float(r.get("wgs84Lon")),
        }
        for r in _all_pages(LIST_URL, params)
        if r.get("hpid")
    ]


def fetch_region(sido: str, sigungu: str) -> list[dict]:
    """ERs with coordinates, each with its realtime beds if the beds API has a row for it.

    sigungu "" = whole 시도. A two-word 시군구 ("수원시 장안구") gets 0 rows from the list API:
    pass the city ("수원시"), as service.nmc_sigungu does for clinics.

    ERs missing from the beds API keep None counts (unknown), never 0.
    """
    beds = {b["hpid"]: b for b in fetch_beds(sido, sigungu)}
    empty = {"er_beds_available": None, "er_beds_total": None, "pediatric_beds_available": None,
             "equipment": dict.fromkeys(EQUIPMENT), "ambulance": None, "updated_at": None}  # fmt: skip
    rooms = []
    for er in fetch_er_list(sido, sigungu):
        if er["lat"] is None or er["lng"] is None:
            continue
        b = beds.get(er["hpid"], {})
        merged = {**er, **{k: b.get(k, v) for k, v in empty.items()}}
        merged["er_phone"] = b.get("er_phone") or er["er_phone"]
        rooms.append(merged)
    return rooms
