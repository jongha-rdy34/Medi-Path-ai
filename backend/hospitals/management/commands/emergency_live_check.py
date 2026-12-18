"""Check the REAL NMC emergency-room APIs (run by a person, never in CI).

    python manage.py emergency_live_check --env-file ../.env           # counts + join check
    python manage.py emergency_live_check --env-file ../.env --record  # + save raw responses

Answers the questions the fixtures cannot (활용가이드 6.0 leaves them open):
- does STAGE2 take a two-word 시군구 ("수원시 장안구") or only the city ("수원시")?
- what do 세종 (no 시군구) and renamed provinces (강원특별자치도/강원도) need?
- how many ERs have a realtime row (join by hpid), and how old is hvidate?
Uses the key DATA_GO_KR_SERVICE_KEY (never printed or saved). About 20 calls in total.
"""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path
from typing import ClassVar

from django.core.management.base import BaseCommand

from hospitals import emergency, http
from hospitals.management.commands.hospital_live_check import Command as HospitalCheck

# (STAGE1/Q0, STAGE2/Q1) pairs to try; fixed regions, no user location involved
REGIONS = [
    ("서울특별시", "강남구"),
    ("경기도", "수원시 장안구"),
    ("경기도", "수원시"),
    ("세종특별자치시", "세종특별자치시"),
    ("세종특별자치시", ""),
    ("강원특별자치도", "춘천시"),
    ("강원도", "춘천시"),
    # 2026-12-09: 세종 worked with an empty STAGE2. Does a whole 시도 work the same way?
    # If yes, collecting the country is 17 calls per round instead of ~250.
    ("서울특별시", ""),
    ("경기도", ""),
]
RECORD_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "recorded"


class Command(BaseCommand):
    help = "Live check of the NMC emergency-room APIs (T60). Needs the real key in the environment."
    requires_system_checks: ClassVar[list] = []

    def add_arguments(self, parser):
        parser.add_argument("--record", action="store_true", help="save raw responses as fixtures")
        parser.add_argument("--env-file", help="read keys from this .env file (never printed)")

    def handle(self, *args, **opts):
        if opts["env_file"]:
            HospitalCheck._load_env_file(self, opts["env_file"])
        ok = bool(os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip())
        self.stdout.write(f"DATA_GO_KR_SERVICE_KEY: {'set' if ok else 'MISSING'}")
        if not ok:
            return
        if opts["record"]:
            RECORD_DIR.mkdir(parents=True, exist_ok=True)
            self._wrap_http_for_recording()
        for sido, sigungu in REGIONS:
            self._check(sido, sigungu)

    def _wrap_http_for_recording(self):
        real_get = http.get

        def recording_get(url, params, headers=None, timeout=http.DEFAULT_TIMEOUT):
            body = real_get(url, params, headers=headers, timeout=timeout)
            op = "beds" if url == emergency.BEDS_URL else "list"
            a = params.get("STAGE1") or params.get("Q0") or "none"
            b = params.get("STAGE2") or params.get("Q1") or "none"
            name = f"er_{op}_{a}_{b}_p{params.get('pageNo')}.xml".replace(" ", "_")
            (RECORD_DIR / name).write_bytes(body)
            return body

        http.get = recording_get

    def _check(self, sido, sigungu):
        self.stdout.write(f"\n{sido!r} / {sigungu!r}")
        try:
            t0 = time.perf_counter()
            beds = emergency.fetch_beds(sido, sigungu)
            ms = (time.perf_counter() - t0) * 1000
            self.stdout.write(f"  beds: {len(beds)}건 ({ms:.0f} ms)")
        except http.SourceUnavailable as e:
            self.stdout.write(f"  beds: FAILED ({e.reason})")
            beds = []
        try:
            rooms = emergency.fetch_er_list(sido, sigungu or None)
            self.stdout.write(f"  list: {len(rooms)}건")
        except http.SourceUnavailable as e:
            self.stdout.write(f"  list: FAILED ({e.reason})")
            return
        bed_ids = {b["hpid"] for b in beds}
        joined = [r for r in rooms if r["hpid"] in bed_ids]
        no_coord = sum(1 for r in rooms if r["lat"] is None)
        self.stdout.write(
            f"  join by hpid: {len(joined)}/{len(rooms)} have beds, "
            f"{len(bed_ids - {r['hpid'] for r in rooms})} beds-only, {no_coord} without coordinates"
        )
        times = sorted(b["updated_at"] for b in beds if b["updated_at"])
        if times:
            now = datetime.now(emergency.KST)
            oldest = (now - datetime.fromisoformat(times[0])).total_seconds() / 60
            newest = (now - datetime.fromisoformat(times[-1])).total_seconds() / 60
            self.stdout.write(f"  hvidate age: newest {newest:.0f} min, oldest {oldest:.0f} min")
        for b in beds[:3]:
            self.stdout.write(
                f"    {b['name']}: hvec={b['er_beds_available']} / hvs01={b['er_beds_total']}"
            )
