"""Short-lived per-session scratch data in the cache (Redis in deployment, approved 2026-12-11).

Holds what must survive between turns but may not go to the database yet: masked evidence
spans until the consult log is written, and the masked input texts of the session until the
user answers the consent question (D). Without consent they simply expire. Entries expire after SCRATCH_TTL_S (default 30 min).
Nothing here is written to the DB, files or logs.
"""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache


def _key(session_id) -> str:
    return f"triage:scratch:{session_id}"


def get(session_id) -> dict:
    return cache.get(_key(session_id)) or {}


def put(session_id, data: dict) -> None:
    cache.set(_key(session_id), data, timeout=settings.SCRATCH_TTL_S)


def update(session_id, **values) -> dict:
    data = get(session_id) | values
    put(session_id, data)
    return data


def pop_key(session_id, name: str):
    data = get(session_id)
    value = data.pop(name, None)
    put(session_id, data)
    return value


def clear(session_id) -> None:
    cache.delete(_key(session_id))
