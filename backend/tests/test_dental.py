"""TS_1 (v1.1.0): "잇몸이 부었어요" had no symptom in the dictionary (41 diseases, none dental),
so the questions repeated and no result came. Gum and tooth expressions now go straight to
치과 (code 49) without questions and without listing unrelated diseases. Emergency rules still
win. The check runs on this turn's text in memory; nothing about it is stored.
"""

import json

import pytest

from tests.contract import validate
from triage import service

pytestmark = pytest.mark.django_db
SESSIONS = "/api/triage/sessions"


def start(client) -> str:
    return client.post(SESSIONS, content_type="application/json").json()["session_id"]


def send(client, sid, text):
    return client.post(
        f"{SESSIONS}/{sid}/messages",
        data=json.dumps({"text": text}),
        content_type="application/json",
    )


@pytest.mark.parametrize(
    "text",
    [
        "잇몸이 부었어요",
        "이가 너무 아파요",
        "찬 물 마시면 이가 시려요",
        "어금니가 욱신거려요",
        "사랑니 쪽이 아파요",
        "치통이 심해요",
        "이빨이 흔들려요",
    ],
)
def test_dental_expressions_go_to_dentistry_at_once(client, text):
    sid = start(client)

    res = send(client, sid, text).json()
    body = client.get(f"{SESSIONS}/{sid}/result").json()

    assert res["status"] == "result_ready"
    validate(body, "TriageResult")
    assert [d["code"] for d in body["recommended_departments"]] == ["49"]
    assert body["predictions"] == []
    assert body["explanation"] == service.DENTAL_EXPLANATION
    assert body["emergency"] is False


@pytest.mark.parametrize(
    "text", ["아이가 아파요", "고양이가 아파요", "머리가 아파요", "이마가 아파요"]
)
def test_other_words_with_i_ga_are_not_dental(text):
    assert not service.DENTAL.search(text)


def test_emergency_still_comes_first(client):
    sid = start(client)

    body = send(client, sid, "이가 아프고 가슴이 아파요").json()

    assert body["emergency"] is True
    result = client.get(f"{SESSIONS}/{sid}/result").json()
    assert result["recommended_departments"][0]["code"] == "24"


def test_dental_answer_in_a_later_turn_also_ends(client):
    sid = start(client)
    assert send(client, sid, "입 안이 불편해요").json()["status"] == "needs_more_info"

    assert send(client, sid, "어디가 불편한가요? → 잇몸").json()["status"] == "result_ready"
    result = client.get(f"{SESSIONS}/{sid}/result").json()
    assert result["recommended_departments"][0]["code"] == "49"
