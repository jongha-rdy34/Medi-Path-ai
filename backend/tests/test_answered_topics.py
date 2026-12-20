"""v1.1.0 P0: the follow-up questions learn which topics the first message already answered
(ml-service 0.7.0 `answered`, codes only) and do not ask them again."""

import json

import pytest

from triage import clients

pytestmark = pytest.mark.django_db
SESSIONS = "/api/triage/sessions"


def test_questions_get_the_topics_the_first_message_answered(client, monkeypatch):
    seen = {}
    real = clients.llm_client.extract_symptoms

    def extract(text):
        out = real(text)
        out.answered = ["onset"]
        return out

    def questions(ids, answered=None):
        seen["answered"] = answered
        return [{"question_id": "q1", "text": "정도는?"}]

    monkeypatch.setattr(clients.llm_client, "extract_symptoms", extract)
    monkeypatch.setattr(clients.llm_client, "next_questions", questions)
    sid = client.post(SESSIONS, content_type="application/json").json()["session_id"]

    res = client.post(
        f"{SESSIONS}/{sid}/messages",
        data=json.dumps({"text": "어제부터 열이 나요"}),
        content_type="application/json",
    )

    assert res.json()["status"] == "needs_more_info"
    assert seen["answered"] == ["onset"]
