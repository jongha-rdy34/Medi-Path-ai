"""v1.1.0 P0: follow-up questions never repeat forever (Claude feedback 2-2, TS_1).

Before: a message with no symptom the dictionary knows ("잇몸이 부었어요") or only "잘 모르겠어요"
answers left the session without symptoms, so it asked again on every turn. Now at most
MAX_QUESTION_ROUNDS rounds are asked; then (or at once when the answers were all "잘 모르겠어요")
the result is built from what is known. With no symptom at all it lists no disease and points to
a general department (contract 0.9.0: predictions may be empty).
"""

import json

import pytest

from tests.contract import validate
from triage import service

pytestmark = pytest.mark.django_db
SESSIONS = "/api/triage/sessions"
NO_SYMPTOM = "잇몸이 부었어요"  # the stub client finds no symptom here, like the real one did


def start(client) -> str:
    return client.post(SESSIONS, content_type="application/json").json()["session_id"]


def send(client, sid, text):
    return client.post(
        f"{SESSIONS}/{sid}/messages",
        data=json.dumps({"text": text}),
        content_type="application/json",
    )


def test_no_symptoms_stops_after_the_question_cap(client):
    sid = start(client)
    statuses = [send(client, sid, NO_SYMPTOM).json()["status"]]
    for _ in range(service.MAX_QUESTION_ROUNDS):
        statuses.append(send(client, sid, "그냥 불편해요").json()["status"])

    assert service.MAX_QUESTION_ROUNDS == 2
    assert statuses == ["needs_more_info", "needs_more_info", "result_ready"]


def test_only_dont_know_answers_without_symptoms_end_at_once(client):
    sid = start(client)
    first = send(client, sid, NO_SYMPTOM).json()
    q = first["questions"][0]["text"]

    res = send(client, sid, f"{q} → 잘 모르겠어요")

    assert res.json()["status"] == "result_ready"


def test_bare_dont_know_without_symptoms_ends_at_once(client):
    sid = start(client)
    send(client, sid, NO_SYMPTOM)

    assert send(client, sid, "잘 모르겠어요").json()["status"] == "result_ready"


def test_result_without_symptoms_lists_no_disease_and_a_general_department(client):
    sid = start(client)
    send(client, sid, NO_SYMPTOM)
    send(client, sid, "잘 모르겠어요")

    body = client.get(f"{SESSIONS}/{sid}/result").json()

    validate(body, "TriageResult")
    assert body["predictions"] == []
    assert body["emergency"] is False
    assert [d["code"] for d in body["recommended_departments"]] == ["23"]  # 가정의학과
    assert body["explanation"] == service.NO_SYMPTOM_EXPLANATION
    assert "진단" not in body["explanation"]


def test_known_symptoms_keep_the_one_question_round(client):
    """Unchanged: with a symptom, one round of questions, then the result."""
    sid = start(client)
    assert send(client, sid, "어제부터 열이 나요").json()["status"] == "needs_more_info"
    assert send(client, sid, "언제부터? → 잘 모르겠어요").json()["status"] == "result_ready"
    body = client.get(f"{SESSIONS}/{sid}/result").json()
    assert body["predictions"]
