"""v1.1.0 P0 (Claude feedback 2-2): questions skip what the user already said and keep the
user's wording.

Extraction also reports which question topics the message already answered (`answered`: onset,
location, severity; topic codes only, never text). The same request passes them to the question
call, which then does not ask them again. No user text goes into the question prompt.
"""

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from llm import gemini
from llm.gemini import GeminiProvider
from llm.provider import ANSWERED_TOPICS, sanitize_answered
from tests.test_llm_provider import VOCAB, FakeModels


def provider(*replies):
    client = SimpleNamespace(models=FakeModels(replies))
    return GeminiProvider(client=client, model="fake-model", vocab=VOCAB, retry_sleep=0), client


def test_extract_reports_answered_topics_and_drops_unknown_ones():
    reply = json.dumps(
        {
            "symptoms": [{"symptom_id": "high_fever", "duration_days": 1, "evidence": "열이 나고"}],
            "answered": ["onset", "location", "onset", "name", 3],
            "emergency_suspected": False,
        }
    )
    p, client = provider(reply)

    result = p.extract_symptoms("어제부터 오른쪽 아랫배가 아프고 열이 나고")

    assert result.answered == ["onset", "location"]
    schema = client.models.calls[0]["config"].response_json_schema
    assert schema["properties"]["answered"]["items"]["enum"] == list(ANSWERED_TOPICS)


def test_sanitize_answered_keeps_known_topics_once_in_order():
    assert sanitize_answered(["severity", "onset", "severity", "x", None]) == ["severity", "onset"]
    assert sanitize_answered("onset") == []


def test_question_prompt_lists_answered_topics_and_keeps_no_text():
    p, client = provider(json.dumps({"questions": [{"question_id": "q1", "text": "정도는?"}]}))

    p.next_questions(["high_fever", "cough"], answered=["onset", "location"])

    contents = client.models.calls[0]["contents"]
    assert "파악한 증상: 고열, 기침" in contents
    assert "이미 답한 항목(다시 묻지 말 것): 시작 시점, 부위" in contents


def test_question_prompt_without_answered_topics_is_unchanged():
    p, client = provider(json.dumps({"questions": []}))

    p.next_questions(["cough"])

    assert client.models.calls[0]["contents"] == "파악한 증상: 기침"


def test_question_instruction_keeps_the_users_words_and_skips_known_symptoms():
    text = gemini.QUESTIONS_INSTRUCTION
    assert "이미 파악한 증상" in text and "다시 묻지 않는다" in text
    assert "더 약하게" in text  # e.g. never turn "열이 나요" into "미열"
    assert "38" in text  # fever: ask the temperature instead of naming a degree


def test_extract_instruction_covers_a_guardian_writing_for_a_child_and_plain_fever():
    text = gemini.EXTRACT_INSTRUCTION
    assert "보호자" in text
    assert "high_fever" in text and "mild_fever" in text


class FakeLLM:
    def __init__(self):
        self.answered = None

    def extract_symptoms(self, text):
        from llm.provider import Extraction, Symptom

        return Extraction(symptoms=[Symptom("cough", evidence="기침")], answered=["onset"])

    def next_questions(self, symptom_ids, answered=None, companions=None):
        self.answered = answered
        return [{"question_id": "q1", "text": "정도는?"}]


def test_endpoints_carry_answered_topics():
    with TestClient(app) as client:
        fake = FakeLLM()
        app.state.llm = fake
        extracted = client.post("/llm/extract", json={"text": "어제부터 기침"}).json()
        asked = client.post(
            "/llm/questions", json={"symptom_ids": ["cough"], "answered": ["onset"]}
        )
        bad = client.post("/llm/questions", json={"symptom_ids": ["cough"], "answered": ["x"]})

    assert extracted["answered"] == ["onset"]
    assert asked.status_code == 200 and fake.answered == ["onset"]
    assert bad.status_code == 422
