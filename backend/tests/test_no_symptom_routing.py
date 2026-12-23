"""v1.1.1 (12/22 live feedback): 17 of 96 consults found no symptom in the dictionary and ended at
가정의학과. Like the dental check (TS_1), two kinds of message now get a department at once:

- the user names a department ("피부과 가고 싶어요") -> that department
- an injury ("아이가 넘어져서 팔을 아파해요") -> 정형외과, with 소아청소년과 for a child;
  a head injury -> 신경외과
A head injury with vomiting or a change in consciousness is an emergency (응급의료에 관한 법률
시행규칙 [별표 1] 1.가), by a rule, not by the LLM alone. Checked on this turn's text in memory
only; nothing about it is stored. The sentences below are made-up test text.
"""

import json

import pytest

from tests.contract import validate
from triage import clients, service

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


def result_of(client, text):
    sid = start(client)
    res = send(client, sid, text).json()
    return res, client.get(f"{SESSIONS}/{sid}/result").json()


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("피부과 가고 싶어요", "14"),
        ("정형외과 가야 하나요?", "05"),
        ("소아과 알려 주세요", "11"),
        ("이비인후과 추천해 주세요", "13"),
        ("신경외과 어디 있어요", "06"),
        ("신경과 진료 받고 싶어요", "02"),
        ("안과 찾고 있어요", "12"),
    ],
)
def test_named_department_without_symptoms_goes_there_at_once(client, text, code):
    res, body = result_of(client, text)

    assert res["status"] == "result_ready"
    validate(body, "TriageResult")
    assert [d["code"] for d in body["recommended_departments"]] == [code]
    assert body["predictions"] == []
    assert body["emergency"] is False


@pytest.mark.parametrize("text", ["불안과 걱정이 많아요", "기분이 좋아요"])
def test_words_that_only_contain_a_department_name_are_not_a_request(text):
    assert service.named_department(text) is None


def test_child_injury_goes_to_orthopedics_with_pediatrics(client):
    res, body = result_of(client, "아이가 넘어져서 팔을 아파해요")

    assert res["status"] == "result_ready"
    validate(body, "TriageResult")
    assert body["recommended_departments"][0]["code"] == "05"
    assert [a["code"] for a in body["department_summary"]["alternatives"]] == ["11"]
    assert body["predictions"] == []
    assert "119" in body["explanation"]


def test_adult_injury_goes_to_orthopedics(client):
    _, body = result_of(client, "계단에서 발을 접질렸어요")

    assert body["recommended_departments"][0]["code"] == "05"
    assert body["department_summary"]["alternatives"] == []


def test_head_injury_without_warning_signs_goes_to_neurosurgery(client):
    _, body = result_of(client, "어제 머리를 부딪쳤어요")

    assert body["emergency"] is False
    assert body["recommended_departments"][0]["code"] == "06"
    # Confirmed 2026-12-23 by the user: signs like those of a brain hemorrhage -> the ER.
    assert body["explanation"] == service.HEAD_INJURY_EXPLANATION
    for sign in ("심한 두통", "구토", "의식", "한쪽", "말이 어눌", "경련", "응급실"):
        assert sign in body["explanation"], sign


@pytest.mark.parametrize(
    "text",
    [
        "아이가 머리를 부딪친 뒤로 계속 토해요",
        "넘어지면서 머리를 다쳤는데 정신이 멍해요",
        "머리를 박고 나서 구토를 했어요",
    ],
)
def test_head_injury_with_vomiting_or_consciousness_change_is_an_emergency(client, text):
    res, body = result_of(client, text)

    assert res["status"] == "result_ready"
    assert body["emergency"] is True
    assert body["recommended_departments"][0]["code"] == "24"
    assert service.HEAD_INJURY_REASON in body["emergency_notice"]["reasons"]


def test_head_injury_emergency_does_not_need_the_llm(client, monkeypatch):
    class Nothing(clients.StubLLMClient):
        def extract_symptoms(self, text):
            return clients.Extracted(symptoms=[], model="stub")

    monkeypatch.setattr(clients, "llm_client", Nothing())
    _, body = result_of(client, "아이가 머리를 부딪친 뒤로 계속 토해요")

    assert body["emergency"] is True


def test_injury_with_only_pain_symptoms_takes_the_injury_route(client, monkeypatch):
    # The LLM often returns only the pain for an injury sentence ("허리를 삐끗했어요" -> back_pain).
    class BackPain(clients.StubLLMClient):
        def extract_symptoms(self, text):
            return clients.Extracted(symptoms=[{"symptom_id": "back_pain"}], model="stub")

    monkeypatch.setattr(clients, "llm_client", BackPain())
    res, body = result_of(client, "허리를 삐끗해서 허리가 아파요")

    assert res["status"] == "result_ready"
    assert body["recommended_departments"][0]["code"] == "05"
    assert body["predictions"] == []


def test_other_symptoms_keep_the_normal_flow(client):
    # A symptom other than pain goes through the model as before, even with an injury word.
    res, _ = result_of(client, "넘어진 뒤로 열이 나요")

    assert res["status"] == "needs_more_info"


def test_no_named_department_or_injury_still_ends_at_family_medicine(client):
    sid = start(client)
    for _ in range(service.MAX_QUESTION_ROUNDS + 1):
        res = send(client, sid, "그냥 컨디션이 이상해요").json()
    body = client.get(f"{SESSIONS}/{sid}/result").json()

    assert res["status"] == "result_ready"
    assert body["recommended_departments"][0]["code"] == service.GENERAL_DEPARTMENT


def test_emergency_comes_first_even_when_a_department_is_named(client):
    # 2026-12-23 user (medical professional): a named department never outranks a warning sign.
    res, body = result_of(client, "피부과 가고 싶은데 가슴이 쥐어짜듯 아파요")

    assert res["status"] == "result_ready"
    assert body["emergency"] is True
    assert body["recommended_departments"][0]["code"] == "24"
