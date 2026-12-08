"""Symptom extraction gets its own, longer time limit and an overall budget (2026-12-08).

LLM_EXTRACT_TIMEOUT_S (15 s) per model call, LLM_EXTRACT_BUDGET_S (25 s) for primary + fallback
together; questions and explanations keep LLM_TIMEOUT_S (8 s).
"""

import pytest

from app.main import load_llm
from llm.gemini import GeminiProvider, LlmTimeout
from tests.test_llm_provider import VOCAB
from tests.test_llm_timeout import EXTRACT_OK, ReadTimeout


class SlowModels:
    """Each call takes `seconds` of fake time; a call past its time limit raises a timeout."""

    def __init__(self, clock, replies):
        self.clock = clock
        self.replies = list(replies)
        self.calls = []

    def generate_content(self, model, contents, config):
        limit = config.http_options.timeout / 1000
        self.calls.append(
            {"model": model, "limit_s": limit, "headers": config.http_options.headers}
        )
        seconds, text = self.replies.pop(0)
        if seconds > limit:
            self.clock.now += limit
            raise ReadTimeout("slow")
        self.clock.now += seconds
        from types import SimpleNamespace

        usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=5)
        return SimpleNamespace(text=text, usage_metadata=usage)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make(*replies, budget=25.0):
    from types import SimpleNamespace

    clock = Clock()
    models = SlowModels(clock, replies)
    p = GeminiProvider(
        client=SimpleNamespace(models=models),
        model="primary",
        fallback_model="backup",
        vocab=VOCAB,
        retry_sleep=0,
        timeout_s=8.0,
        extract_timeout_s=15.0,
        extract_budget_s=budget,
    )
    p.clock = clock
    return p, models.calls, clock


def test_extraction_gets_its_own_longer_limit():
    p, calls, _ = make((12, EXTRACT_OK))  # 12 s: over the 8 s default, under 15 s

    ex = p.extract_symptoms("기침이 나요")

    assert [s.symptom_id for s in ex.symptoms] == ["cough"]
    assert calls[0]["limit_s"] == 15.0


def test_questions_and_explanations_keep_the_short_limit():
    p, calls, _ = make((1, '{"questions": []}'), (1, "설명입니다."))

    p.next_questions(["cough"])
    p.explain(["감기"], ["cough"])

    assert [c["limit_s"] for c in calls] == [8.0, 8.0]


def test_fallback_only_gets_what_is_left_of_the_budget():
    p, calls, clock = make((99, ""), (5, EXTRACT_OK))  # primary times out at 15 s

    start = clock.now
    p.extract_symptoms("기침이 나요")

    assert [c["model"] for c in calls] == ["primary", "backup"]
    assert calls[1]["limit_s"] == 10.0  # 25 - 15
    assert clock.now - start <= 25.0


def test_both_models_slow_stays_within_the_budget_and_raises_timeout():
    p, _calls, clock = make((99, ""), (99, ""))

    start = clock.now
    with pytest.raises(LlmTimeout):
        p.extract_symptoms("기침이 나요")

    assert clock.now - start == 25.0


def test_no_fallback_when_almost_nothing_is_left():
    p, calls, _ = make((99, ""), (1, EXTRACT_OK), budget=16.0)  # 1 s left after the primary

    with pytest.raises(LlmTimeout):
        p.extract_symptoms("기침이 나요")

    assert [c["model"] for c in calls] == ["primary"]


def test_server_deadline_stays_at_least_10_seconds_for_a_short_remaining_budget():
    p, calls, _ = make((99, ""), (1, EXTRACT_OK), budget=20.0)  # fallback gets 5 s

    p.extract_symptoms("기침이 나요")

    assert calls[1]["limit_s"] == 5.0
    assert int(calls[1]["headers"]["X-Server-Timeout"]) >= 10


def test_limits_come_from_settings(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    for k in ("LLM_EXTRACT_TIMEOUT_S", "LLM_EXTRACT_BUDGET_S", "LLM_TIMEOUT_S"):
        monkeypatch.delenv(k, raising=False)

    p = load_llm()
    assert (p.timeout_s, p.extract_timeout_s, p.extract_budget_s) == (8.0, 15.0, 25.0)

    monkeypatch.setenv("LLM_EXTRACT_TIMEOUT_S", "12")
    monkeypatch.setenv("LLM_EXTRACT_BUDGET_S", "20")
    p = load_llm()
    assert (p.extract_timeout_s, p.extract_budget_s) == (12.0, 20.0)
