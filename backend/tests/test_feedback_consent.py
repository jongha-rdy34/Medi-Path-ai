"""D (2026-12-11): result feedback (1-5), optional visited department and app opinion, and the
consent question for not-helpful results.

Input text lives only in the session scratch (Redis in deployment, TTL 30 min) until the user
allows it. Allowed: masked, one consented_text row, deleted after 30 days. Refused or never
answered: gone with the scratch. Before consent nothing reaches the DB, logs or files.
"""

import json
import logging
from datetime import timedelta

import pytest
from django.utils import timezone

from tests.test_consult_log import EvidenceLLM
from tests.test_triage_api import create, send
from triage import clients, ephemeral
from triage.models import ConsentedText, ConsultFeedback, ConsultLog

pytestmark = pytest.mark.django_db
SESSIONS = "/api/triage/sessions"


@pytest.fixture(autouse=True)
def llm(monkeypatch):
    monkeypatch.setattr(clients, "llm_client", EvidenceLLM())


def finished(client, *texts):
    sid = create(client).json()["session_id"]
    for t in texts or ("어제부터 열이 나고 기침과 가래가 나와요 010-9876-5432",):
        res = send(client, sid, t)
    assert res.json()["status"] == "result_ready"
    return sid


def feedback(client, sid, **body):
    return client.post(
        f"{SESSIONS}/{sid}/feedback", data=json.dumps(body), content_type="application/json"
    )


def consent(client, sid, allow):
    return client.post(
        f"{SESSIONS}/{sid}/consent",
        data=json.dumps({"allow": allow}),
        content_type="application/json",
    )


# --- feedback -----------------------------------------------------------------------------------


def test_feedback_is_saved_on_the_consult_log(client):
    sid = finished(client)

    res = feedback(
        client,
        sid,
        rating=5,
        visited_department_code="01",
        opinion="결과가 빨리 나와요 test@example.com",
    )

    assert res.status_code == 200
    assert res.json() == {"saved": True, "ask_consent": False}
    fb = ConsultFeedback.objects.get()
    assert fb.consult_log == ConsultLog.objects.get()
    assert (fb.rating, fb.visited_department_code) == (5, "01")
    assert fb.opinion_masked == "결과가 빨리 나와요 [이메일]"
    assert fb.hour_bucket.minute == 0 and fb.source == "live"


def test_not_helpful_asks_for_consent_and_again_replaces(client):
    sid = finished(client)

    assert feedback(client, sid, rating=4).json()["ask_consent"] is False
    assert feedback(client, sid, rating=2).json() == {"saved": True, "ask_consent": True}
    assert ConsultFeedback.objects.get().rating == 2  # one row per result


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"rating": 0},
        {"rating": 6},
        {"rating": "5"},
        {"rating": True},
        {"rating": 3, "visited_department_code": "99"},
        {"rating": 3, "opinion": "가" * 501},
        {"rating": 3, "extra": 1},
    ],
)
def test_feedback_validation(client, body):
    sid = finished(client)

    res = feedback(client, sid, **body)

    assert res.status_code == 422 and res.json()["code"] == "validation_error"
    assert not ConsultFeedback.objects.exists()


def test_feedback_before_result_and_unknown_session(client):
    sid = create(client).json()["session_id"]

    assert feedback(client, sid, rating=3).json()["code"] == "result_not_ready"
    res = feedback(client, "00000000-0000-0000-0000-000000000000", rating=3)
    assert res.status_code == 404


# --- consent ------------------------------------------------------------------------------------


def test_text_waits_only_in_the_scratch_until_consent(client, caplog):
    caplog.set_level(logging.DEBUG)
    sid = finished(client, "머리가 아파요 010-9876-5432", "질문 → 어제부터 / 열 → 있어요")

    assert not ConsentedText.objects.exists()
    texts = ephemeral.get(sid)["texts"]
    assert texts == ["머리가 아파요 [전화번호]", "질문 → 어제부터 / 열 → 있어요"]  # masked
    assert "머리가 아파요" not in caplog.text


def test_allow_moves_masked_text_to_the_table_for_30_days(client):
    sid = finished(client, "머리가 아파요 010-9876-5432", "질문 → 어제부터")
    feedback(client, sid, rating=1)

    res = consent(client, sid, True)

    assert res.status_code == 200 and res.json() == {"saved": True}
    row = ConsentedText.objects.get()
    assert row.text_masked == "머리가 아파요 [전화번호] / 질문 → 어제부터"
    assert row.consult_log == ConsultLog.objects.get()
    assert abs(row.expires_at - (timezone.now() + timedelta(days=30))) < timedelta(minutes=1)
    assert "texts" not in ephemeral.get(sid)
    assert consent(client, sid, True).json()["code"] == "consent_expired"  # once


def test_refuse_discards_the_text(client):
    sid = finished(client)
    feedback(client, sid, rating=2)

    assert consent(client, sid, False).json() == {"saved": False}

    assert not ConsentedText.objects.exists()
    assert "texts" not in ephemeral.get(sid)


def test_consent_only_after_a_not_helpful_rating(client):
    sid = finished(client)
    assert consent(client, sid, True).json()["code"] == "consent_not_applicable"
    feedback(client, sid, rating=4)
    assert consent(client, sid, True).json()["code"] == "consent_not_applicable"
    assert not ConsentedText.objects.exists()


def test_scratch_expired_means_nothing_to_save(client):
    sid = finished(client)
    feedback(client, sid, rating=1)
    ephemeral.clear(sid)  # what the 30-minute TTL does

    res = consent(client, sid, True)

    assert res.status_code == 409 and res.json()["code"] == "consent_expired"
    assert not ConsentedText.objects.exists()


@pytest.mark.parametrize("body", [{}, {"allow": "yes"}, {"allow": True, "text": "x"}])
def test_consent_validation(client, body):
    sid = finished(client)
    feedback(client, sid, rating=1)

    res = client.post(
        f"{SESSIONS}/{sid}/consent", data=json.dumps(body), content_type="application/json"
    )

    assert res.status_code == 422


def test_responses_match_the_contract(client):
    from tests.contract import validate

    sid = finished(client)
    body = {"rating": 2, "visited_department_code": "01", "opinion": "좋아요"}
    validate(body, "FeedbackRequest")
    validate({"rating": 1, "visited_department_code": ""}, "FeedbackRequest")
    validate(feedback(client, sid, **body).json(), "FeedbackResponse")
    validate({"allow": True}, "ConsentRequest")
    validate(consent(client, sid, True).json(), "ConsentResponse")
    validate(consent(client, sid, True).json(), "Error")
