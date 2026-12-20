"""Emergency-room bed producer (T60, @ley-21): NMC public API -> Kafka.

Collects raw rows and leaves all cleaning to Flink (pipeline/flink/er_beds.sql):
- topic `er-beds`: realtime available beds (getEmrrmRltmUsefulSckbdInfoInqire), one message per
  emergency room, every 10 minutes for 서울·경기 and every 60 minutes elsewhere.
- topic `er-list`: emergency institutions with coordinates (getEgytListInfoInqire), once a day.
Key = hpid, value = JSON of the raw string fields plus `sido` and `collected_at` (+09:00).

Why these numbers: the development key allows 1,000 calls a day per operation (#30). The beds
operation then uses 2 x 144 + 14 x 24 = 624 calls a day. An empty STAGE2 returns a whole 시도
(live check 2026-12-09, backend/hospitals/README.md), so each round is one call per 시도.

    python -m kafka.er_producer               # run forever (compose service `er-producer`)
    python -m kafka.er_producer --once --dry  # one round, print counts per 시도, send nothing

Environment: DATA_GO_KR_SERVICE_KEY (Decoding key, never logged), KAFKA_BOOTSTRAP (default
kafka:9092). Client: confluent-kafka Producer, https://docs.confluent.io/platform/current/clients/
confluent-kafka-python/html/index.html (produce, poll, flush).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

log = logging.getLogger("er_producer")

KST = timezone(timedelta(hours=9))
BASE = "https://apis.data.go.kr/B552657/ErmctInfoInqireService"
BEDS_URL = f"{BASE}/getEmrrmRltmUsefulSckbdInfoInqire"
LIST_URL = f"{BASE}/getEgytListInfoInqire"
BEDS_TOPIC, LIST_TOPIC = "er-beds", "er-list"
PAGE_SIZE, MAX_PAGES, TIMEOUT_S = 100, 20, 10

# 16 시도, current official names. Old names return 0 rows (live checks 2026-12-09 and -20):
# 강원도 -> 강원특별자치도, and 광주광역시 + 전라남도 merged into 전남광주통합특별시 on 2026-07-01.
SIDO = [
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "대전광역시", "울산광역시",
    "세종특별자치시", "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도",
    "전남광주통합특별시", "경상북도", "경상남도", "제주특별자치도",
]  # fmt: skip
# Name sent to the API where it differs: Q0=전남 returned the 70 전남광주통합특별시 rooms
# (Q0=광주 also matched a 경기도 광주시 hospital). Rows keep the address's 시도 (sido_of).
QUERY_NAME = {"전남광주통합특별시": "전남"}
FAST_SIDO = {"서울특별시", "경기도"}  # backend/hospitals/emergency_rooms.py uses the same split
FAST_MIN, SLOW_MIN, LIST_HOURS = 10, 60, 24

BEDS_FIELDS = ["hvec", "hvs01", "hv28", "hvctayn", "hvmriayn", "hvangioayn", "hvventiayn",
               "hvamyn", "hvidate", "dutyName", "dutyTel3"]  # fmt: skip
LIST_FIELDS = ["dutyName", "dutyEmclsName", "dutyAddr", "dutyTel1", "dutyTel3",
               "wgs84Lat", "wgs84Lon"]  # fmt: skip


class SourceError(Exception):
    pass


def http_get(url: str, params: dict) -> bytes:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return resp.read()
    except OSError as e:  # URLError, timeouts; the message has no key (urlopen errors omit query)
        raise SourceError(type(e).__name__) from None


def parse(body: bytes) -> tuple[list[dict], int]:
    """Items and totalCount from the data.go.kr XML envelope."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise SourceError("not xml") from None
    code = root.findtext("header/resultCode") or root.findtext(".//returnReasonCode")
    if code not in ("00", "0"):
        raise SourceError(f"result {code}")
    items = [{c.tag: (c.text or "").strip() for c in it} for it in root.iterfind("body/items/item")]
    return items, int(root.findtext("body/totalCount") or 0)


def fetch_all(get: Callable[[str, dict], bytes], url: str, params: dict) -> list[dict]:
    rows: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        items, total = parse(get(url, {**params, "pageNo": page, "numOfRows": PAGE_SIZE}))
        rows.extend(items)
        if not items or len(rows) >= total:
            break
    return rows


def sido_of(row: dict, default: str) -> str:
    """The 시도 from the address prefix (list rows), else the queried one. A name query can match
    other regions (Q0=광주 also returned a 경기도 광주시 hospital), so it is only the fallback."""
    addr = row.get("dutyAddr") or ""
    return next((s for s in SIDO if addr.startswith(s)), default)


def messages(rows: list[dict], fields: list[str], sido: str, collected_at: str):
    for r in rows:
        if r.get("hpid"):
            value = {"hpid": r["hpid"], "sido": sido_of(r, sido), "collected_at": collected_at}
            value.update({f: r.get(f) or None for f in fields})
            yield r["hpid"], value


@dataclass
class Collector:
    key: str
    send: Callable[[str, str, dict], None]
    get: Callable[[str, dict], bytes] = http_get
    clock: Callable[[], datetime] = lambda: datetime.now(KST)
    calls: dict = field(default_factory=dict)  # (date, operation) -> count, for the daily quota

    def _count(self, op: str) -> None:
        k = (self.clock().date().isoformat(), op)
        self.calls[k] = self.calls.get(k, 0) + 1

    def collect(self, sido: str, op: str) -> int:
        url, topic, fields = (
            (BEDS_URL, BEDS_TOPIC, BEDS_FIELDS)
            if op == "beds"
            else (LIST_URL, LIST_TOPIC, LIST_FIELDS)
        )
        q = QUERY_NAME.get(sido, sido)  # the API's name; messages keep the official one
        params = {
            "serviceKey": self.key,
            **({"STAGE1": q, "STAGE2": ""} if op == "beds" else {"Q0": q}),
        }
        counting_get = self._counting(op)
        rows = fetch_all(counting_get, url, params)
        now = self.clock().isoformat(timespec="seconds")
        n = 0
        for key, value in messages(rows, fields, sido, now):
            self.send(topic, key, value)
            n += 1
        return n

    def _counting(self, op: str):
        def get(url, params):
            self._count(op)
            return self.get(url, params)

        return get


def interval(sido: str) -> timedelta:
    return timedelta(minutes=FAST_MIN if sido in FAST_SIDO else SLOW_MIN)


@dataclass
class Schedule:
    """Next due time per (sido, operation). Everything is due at start."""

    start: datetime
    due: dict = field(default_factory=dict)

    def __post_init__(self):
        for s in SIDO:
            self.due[(s, "list")] = self.start
            self.due[(s, "beds")] = self.start

    def pending(self, now: datetime) -> list[tuple[str, str]]:
        # list first so a new room has coordinates before its beds arrive
        jobs = [k for k, t in self.due.items() if t <= now]
        return sorted(jobs, key=lambda k: (k[1] != "list", SIDO.index(k[0])))

    def done(self, job: tuple[str, str], now: datetime) -> None:
        sido, op = job
        self.due[job] = now + (timedelta(hours=LIST_HOURS) if op == "list" else interval(sido))

    def next_due(self) -> datetime:
        return min(self.due.values())


def run_round(c: Collector, sched: Schedule, now: datetime) -> dict:
    counts: dict = {}
    for job in sched.pending(now):
        try:
            counts[job] = c.collect(*job)
        except SourceError as e:
            log.warning("collect failed sido=%s op=%s reason=%s", job[0], job[1], e)
            counts[job] = None
            sched.due[job] = now + timedelta(minutes=FAST_MIN)  # retry soon, not every second
            continue
        sched.done(job, now)
    return counts


def kafka_sender(bootstrap: str):
    from confluent_kafka import Producer  # imported here so tests need no Kafka client

    p = Producer({"bootstrap.servers": bootstrap, "acks": "all", "enable.idempotence": True})

    def send(topic: str, key: str, value: dict) -> None:
        p.produce(topic, key=key.encode(), value=json.dumps(value, ensure_ascii=False).encode())
        p.poll(0)

    return send, p.flush


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--once", action="store_true", help="one round, then exit")
    ap.add_argument("--dry", action="store_true", help="print counts, send nothing to Kafka")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if not key:
        log.error("DATA_GO_KR_SERVICE_KEY is missing")
        return 2
    if args.dry:
        send, flush = (lambda topic, k, v: None), (lambda *_: 0)
    else:
        send, flush = kafka_sender(os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092"))
    c = Collector(key=key, send=send)
    sched = Schedule(start=c.clock())
    while True:
        now = c.clock()
        counts = run_round(c, sched, now)
        flush(10)
        for (sido, op), n in counts.items():
            log.info("sido=%s op=%s rows=%s", sido, op, "FAILED" if n is None else n)
        today = now.date().isoformat()
        log.info("calls today: beds=%s list=%s", c.calls.get((today, "beds"), 0),
                 c.calls.get((today, "list"), 0))  # fmt: skip
        if args.once:
            return 0
        time.sleep(max(1.0, (sched.next_due() - c.clock()).total_seconds()))


if __name__ == "__main__":
    sys.exit(main())
