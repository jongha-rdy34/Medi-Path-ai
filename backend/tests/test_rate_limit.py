"""Burst limit on POST .../messages (2026-12-16, v1.1.0 SSAFY release).

Counters live only in the cache (Redis in production) with a 60 s TTL. The client IP is never
stored: its key is an HMAC, and nothing reaches the DB or the logs.
"""

import json
import logging

import pytest
from django.core.cache import cache

from tests import contract
from tests.test_triage_api import create
from triage import ratelimit, service
from triage.models import TriageSession

pytestmark = pytest.mark.django_db

SESSIONS = "/api/triage/sessions"
TEXT = "어제부터 열이 나고 기침이 나요"


@pytest.fixture(autouse=True)
def limits(settings):
    cache.clear()
    settings.RATE_LIMIT_SESSION_PER_MIN = 0
    settings.RATE_LIMIT_IP_PER_MIN = 0
    settings.RATE_LIMIT_GLOBAL_PER_MIN = 0
    yield settings
    cache.clear()


def send(client, sid, ip="203.0.113.7"):
    return client.post(
        f"{SESSIONS}/{sid}/messages",
        data=json.dumps({"text": TEXT}),
        content_type="application/json",
        HTTP_X_FORWARDED_FOR=ip,
    )


def new_session(client):
    return create(client).json()["session_id"]


def assert_limited(res):
    assert res.status_code == 429
    body = res.json()
    contract.validate(body, "Error")
    assert body == {"code": "rate_limited", "message": ratelimit.MESSAGE}


def test_off_by_default_in_tests(client):
    sid = new_session(client)
    for _ in range(8):
        TriageSession.objects.filter(pk=sid).update(status="collecting", turns=0)
        assert send(client, sid).status_code == 200


def test_same_session_too_fast(client, limits):
    limits.RATE_LIMIT_SESSION_PER_MIN = 2
    sid, other = new_session(client), new_session(client)
    for _ in range(2):
        TriageSession.objects.filter(pk=sid).update(status="collecting", turns=0)
        assert send(client, sid).status_code == 200
    TriageSession.objects.filter(pk=sid).update(status="collecting", turns=0)

    assert_limited(send(client, sid))
    assert send(client, other).status_code == 200


def test_same_ip_across_sessions(client, limits):
    limits.RATE_LIMIT_IP_PER_MIN = 3
    for _ in range(3):
        assert send(client, new_session(client)).status_code == 200

    assert_limited(send(client, new_session(client)))
    assert send(client, new_session(client), ip="198.51.100.9").status_code == 200


def test_ip_is_the_last_forwarded_value_set_by_caddy(client, limits):
    limits.RATE_LIMIT_IP_PER_MIN = 1
    assert send(client, new_session(client), ip="1.1.1.1, 203.0.113.7").status_code == 200

    assert_limited(send(client, new_session(client), ip="2.2.2.2, 203.0.113.7"))


def test_whole_server_limit_protects_the_llm_quota(client, limits, monkeypatch):
    limits.RATE_LIMIT_GLOBAL_PER_MIN = 2
    calls = []
    orig = service.handle_message
    monkeypatch.setattr(service, "handle_message", lambda *a: calls.append(1) or orig(*a))
    assert send(client, new_session(client), ip="198.51.100.1").status_code == 200
    assert send(client, new_session(client), ip="198.51.100.2").status_code == 200

    sid = new_session(client)
    assert_limited(send(client, sid, ip="198.51.100.3"))
    assert len(calls) == 2  # the limited message never reached the LLM
    assert TriageSession.objects.get(pk=sid).turns == 0  # session unchanged: retry works


def test_window_resets_after_a_minute(client, limits, monkeypatch):
    limits.RATE_LIMIT_GLOBAL_PER_MIN = 1
    now = [1_000_000.0]
    monkeypatch.setattr(ratelimit.time, "time", lambda: now[0])
    assert send(client, new_session(client)).status_code == 200
    assert_limited(send(client, new_session(client)))

    now[0] += 60
    assert send(client, new_session(client)).status_code == 200


def test_ip_is_not_stored_in_keys_or_logs(client, limits, caplog):
    limits.RATE_LIMIT_IP_PER_MIN = 1
    caplog.set_level(logging.INFO)
    send(client, new_session(client), ip="203.0.113.77")
    send(client, new_session(client), ip="203.0.113.77")

    keys = " ".join(str(k) for k in cache._cache)  # LocMemCache in tests
    assert "203.0.113.77" not in keys and "rl:ip:" in keys
    assert "203.0.113.77" not in caplog.text
    assert "rate_limited scope=ip" in caplog.text


def test_contract_documents_429():
    import yaml

    doc = yaml.safe_load(contract.OPENAPI.read_text(encoding="utf-8"))
    responses = doc["paths"]["/api/triage/sessions/{session_id}/messages"]["post"]["responses"]
    assert "429" in responses
