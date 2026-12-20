"""TS_3 (v1.1.0): "어제부터 너무 졸려요" was extracted as altered_sensorium (의식 변화), so the
rule altered_consciousness sent the user to 119.

Plain drowsiness or tiredness becomes lethargy. A span that says the person cannot be woken,
does not respond or is confused stays altered_sensorium / coma, so the emergency rule still fires.
Both sides are tested; the rule file itself is unchanged.
"""

import json
from types import SimpleNamespace

import pytest

from llm import gemini
from llm.gemini import GeminiProvider
from llm.provider import load_symptom_dictionary, sanitize_symptoms
from safety.red_flags import Observation, check
from tests.test_llm_provider import FakeModels

VOCAB = {"altered_sensorium": "의식 변화", "coma": "혼수", "lethargy": "무기력", "fatigue": "피로"}
ALLOWED = set(VOCAB)


def extracted(sid, evidence, text=None):
    items = [{"symptom_id": sid, "evidence": evidence}]
    return sanitize_symptoms(items, ALLOWED, text or evidence)


@pytest.mark.parametrize(
    "evidence",
    ["너무 졸려요", "자꾸 졸음이 와요", "잠이 쏟아져요", "계속 피곤하고 졸려요", "나른해요"],
)
def test_plain_drowsiness_is_lethargy_and_not_an_emergency(evidence):
    out = extracted("altered_sensorium", evidence)

    assert [s.symptom_id for s in out] == ["lethargy"]
    assert not check([Observation(s.symptom_id) for s in out]).is_emergency


@pytest.mark.parametrize(
    ("sid", "evidence"),
    [
        ("altered_sensorium", "졸려하다가 깨워도 반응이 없어요"),
        ("altered_sensorium", "졸린 듯 정신이 혼미해요"),
        ("altered_sensorium", "의식이 흐려져요"),
        ("altered_sensorium", "자꾸 졸고 횡설수설해요"),
        ("coma", "잠든 것처럼 깨워도 안 일어나요"),
        ("altered_sensorium", "졸리더니 말을 못 알아들어요"),
    ],
)
def test_unresponsive_or_confused_stays_an_emergency(sid, evidence):
    out = extracted(sid, evidence)

    assert [s.symptom_id for s in out] == [sid]
    assert check([Observation(sid)]).is_emergency


def test_relabelled_symptom_is_not_duplicated():
    items = [
        {"symptom_id": "lethargy", "evidence": "기운이 없고"},
        {"symptom_id": "altered_sensorium", "evidence": "너무 졸려요"},
    ]
    out = sanitize_symptoms(items, ALLOWED, "기운이 없고 너무 졸려요")
    assert [s.symptom_id for s in out] == ["lethargy"]


def test_dictionary_lists_drowsiness_under_lethargy():
    assert "졸림" in load_symptom_dictionary()["lethargy"]


def test_extract_instruction_separates_drowsiness_from_altered_consciousness():
    text = gemini.EXTRACT_INSTRUCTION
    assert "졸" in text and "lethargy" in text and "altered_sensorium" in text


def test_gemini_extraction_applies_the_guard():
    reply = json.dumps(
        {
            "symptoms": [{"symptom_id": "altered_sensorium", "evidence": "너무 졸려요"}],
            "emergency_suspected": False,
        }
    )
    client = SimpleNamespace(models=FakeModels([reply]))
    p = GeminiProvider(client=client, model="fake", vocab=VOCAB, retry_sleep=0)

    assert [s.symptom_id for s in p.extract_symptoms("어제부터 너무 졸려요").symptoms] == [
        "lethargy"
    ]
