"""TS_2 (v1.1.0): 식은땀·어지럼·손떨림 got no question about 배고픔·두근거림·불안, the signs that
tell hypoglycemia apart. The question call now gets, from the model itself, the strongest
missing symptoms of the top candidates (symptom names only, never disease names) and offers
them as companion choices."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from llm import gemini
from llm.gemini import GeminiProvider
from tests.test_llm_provider import VOCAB, FakeModels
from tests.test_model import trained
from triage.data import RISK_FACTORS
from triage.model import TriageModel


def test_companions_are_missing_symptoms_of_the_top_candidates():
    model = trained()

    hints = model.companion_symptoms(["rash"], top=2, n=3)

    assert "rash" not in hints
    assert "itch" in hints  # eczema's strongest missing sign
    assert len(hints) <= 3 and len(set(hints)) == len(hints)
    assert not set(hints) & set(RISK_FACTORS)


def test_question_prompt_lists_companion_names_without_disease_names():
    reply = json.dumps({"questions": [{"question_id": "q1", "text": "함께 있나요?"}]})
    client = SimpleNamespace(models=FakeModels([reply]))
    p = GeminiProvider(client=client, model="fake", vocab=VOCAB, retry_sleep=0)

    p.next_questions(["cough"], companions=["high_fever", "chest_pain", "unknown_id"])

    contents = client.models.calls[0]["contents"]
    assert "함께 확인할 증상: 고열, 흉통" in contents
    assert "unknown_id" not in contents
    assert "함께 확인할 증상" in gemini.QUESTIONS_INSTRUCTION


MODEL = Path(__file__).resolve().parents[1] / "models" / "dropout-2026.11.0.joblib"


@pytest.mark.skipif(not MODEL.exists(), reason="model file is built locally, not committed")
def test_hypoglycemia_signs_are_offered_for_cold_sweat_dizziness_palpitations():
    model = TriageModel.load(MODEL)

    hints = model.companion_symptoms(["sweating", "dizziness", "palpitations"])

    assert {"excessive_hunger", "anxiety"} & set(hints)
    assert "chest_pain" in hints  # heart attack is a candidate: its red flag gets asked too
