"""Burst limit for POST /api/triage/sessions/{id}/messages (2026-12-16, before v1.1.0).

Three fixed one-minute windows, checked before any LLM call:
  session  RATE_LIMIT_SESSION_PER_MIN  one person sending too fast
  ip       RATE_LIMIT_IP_PER_MIN       scripts / reload loops (loose: a classroom shares one IP)
  global   RATE_LIMIT_GLOBAL_PER_MIN   keeps the whole server under the Gemini free tier
                                       (2 models x 15 RPM; a message makes 1-2 calls)
0 turns a window off.

Storage rule (AGENTS.md section 4): counters live only in the cache (Redis) with a TTL; the IP is
never stored or logged, only an HMAC of it is used inside the cache key.

The client IP comes from X-Forwarded-For, which Caddy sets itself and does not take from the
client ("the proxy will ignore their values from incoming requests, to prevent spoofing",
https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#defaults). The last value is
the one Caddy added.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time

from django.conf import settings
from django.core.cache import cache

from triage.errors import ApiError

log = logging.getLogger(__name__)

WINDOW_S = 60
MESSAGE = "지금 요청이 많아요. 1분 뒤 다시 시도해 주세요."


def client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    last = forwarded.split(",")[-1].strip()
    return last or request.META.get("REMOTE_ADDR", "")


def _ip_key(ip: str) -> str:
    digest = hmac.new(settings.CONSULT_HASH_KEY.encode(), ip.encode(), hashlib.sha256)
    return digest.hexdigest()[:16]


def _over(name: str, ident: str, limit: int, minute: int) -> bool:
    key = f"rl:{name}:{ident}:{minute}"
    cache.add(key, 0, WINDOW_S + 5)
    try:
        count = cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, WINDOW_S + 5)
        count = 1
    return count > limit


def check(request, session_id) -> None:
    """Raises 429 rate_limited when a window is full; counts the message otherwise."""
    minute = int(time.time() // WINDOW_S)
    windows = (
        ("session", str(session_id), settings.RATE_LIMIT_SESSION_PER_MIN),
        ("ip", _ip_key(client_ip(request)), settings.RATE_LIMIT_IP_PER_MIN),
        ("global", "all", settings.RATE_LIMIT_GLOBAL_PER_MIN),
    )
    for name, ident, limit in windows:
        if limit > 0 and _over(name, ident, limit, minute):
            log.warning("rate_limited scope=%s", name)
            raise ApiError(429, "rate_limited", MESSAGE)
