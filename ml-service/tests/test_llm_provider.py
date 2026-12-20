"""T13 offline tests: GeminiProvider parsing and safety filters with a fake client."""

import json
from types import SimpleNamespace

import pytest
from google.genai import errors

from llm.gemini import GeminiProvider
from llm.provider import (
    BLOCKED_QUESTION_TERMS,
    FALLBACK_EXPLANATION,
    filter_questions,
    sanitize_explanation,
)
from triage.data import RISK_FACTORS

VOCAB = {
    "high_fever": "고열",
    "cough": "기침",
    "chest_pain": "흉통",
    **{r: r for r in RISK_FACTORS},
}


class FakeModels:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        usage = SimpleNamespace(prompt_token_count=100, candidates_token_count=20)
        return SimpleNamespace(text=reply, usage_metadata=usage)


def provider(*replies):
    client = SimpleNamespace(models=FakeModels(replies))
    return GeminiProvider(client=client, model="fake-model", vocab=VOCAB, retry_sleep=0), client


def test_extract_parses_json_and_drops_unknown_and_risk_factor_ids():
    reply = json.dumps(
        {
            "symptoms": [
                {"symptom_id": "high_fever", "duration_days": 1, "evidence": "열이 나고"},
                {"symptom_id": "cough", "severity": "very bad", "evidence": "기침해요"},
                {"symptom_id": "family_history", "evidence": "어제부터"},
                {"symptom_id": "made_up", "evidence": "어제부터"},
            ],
            "emergency_suspected": False,
        }
    )
    p, _ = provider(reply)

    result = p.extract_symptoms("어제부터 열이 나고 기침해요")

    assert result.parsed is True
    assert [s.symptom_id for s in result.symptoms] == ["high_fever", "cough"]
    assert result.symptoms[0].duration_days == 1 and result.symptoms[1].severity is None
    assert result.prompt_tokens == 100 and result.output_tokens == 20


def test_prompt_dictionary_excludes_risk_factors_and_forbids_them():
    p, client = provider(json.dumps({"symptoms": [], "emergency_suspected": False}))
    p.extract_symptoms("text")

    config = client.models.calls[0]["config"]
    lines = config.system_instruction.splitlines()
    listed = {line.split(":")[0] for line in lines if ":" in line}
    assert {"high_fever", "cough", "chest_pain"} <= listed
    assert not listed & set(RISK_FACTORS)
    assert config.response_mime_type == "application/json"
    # Gemini rejects a symptom_id enum this large (400), so the dictionary + sanitizer enforce ids.
    props = config.response_json_schema["properties"]["symptoms"]["items"]["properties"]
    assert props["symptom_id"] == {"type": "string"}
    assert "성 접촉" in config.system_instruction and "가족력" in config.system_instruction


def test_invalid_json_counts_as_parse_failure():
    p, _ = provider("not json")

    result = p.extract_symptoms("text")

    assert result.parsed is False and result.symptoms == []


def test_rate_limit_is_retried():
    limited = errors.ClientError(
        429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}}
    )
    p, client = provider(
        limited, json.dumps({"symptoms": [], "emergency_suspected": True, "emergency_reason": "x"})
    )

    result = p.extract_symptoms("text")

    assert result.parsed and result.emergency_suspected and len(client.models.calls) == 2


def test_questions_about_risk_factors_or_identity_are_removed():
    questions = [
        {"question_id": "q1", "text": "열은 언제부터 났나요?"},
        {"question_id": "q2", "text": "최근 성관계가 있었나요?"},
        {"question_id": "q3", "text": "가족 중에 같은 병을 앓은 분이 있나요?"},
        {"question_id": "q4", "text": "주소를 알려 주세요"},
        {"question_id": "q5", "text": "기침에 피가 섞이나요?", "choices": ["예", "아니오"]},
        {"question_id": "q6", "text": "가래 색은 어떤가요?"},
    ]

    kept = filter_questions(questions)

    assert [q["question_id"] for q in kept] == ["q1", "q5", "q6"]
    assert {"성관계", "가족", "주소"} <= set(BLOCKED_QUESTION_TERMS) | {"가족"}


def test_next_questions_returns_at_most_three_filtered_questions():
    reply = json.dumps(
        {
            "questions": [
                {"question_id": f"q{i}", "text": t}
                for i, t in enumerate(
                    ["가족력이 있나요?", "언제부터?", "열은?", "기침은?", "가래는?"]
                )
            ]
        }
    )
    p, _ = provider(reply)

    qs = p.next_questions(["high_fever"])

    assert [q["text"] for q in qs] == ["언제부터?", "열은?", "기침은?"]


def test_questions_keep_multi_only_when_it_is_a_real_multi_choice():
    questions = [
        {
            "question_id": "q1",
            "text": "함께 있는 증상은?",
            "choices": ["오한", "근육통"],
            "multi": True,
        },
        {"question_id": "q2", "text": "언제부터?", "choices": ["오늘", "어제"], "multi": "yes"},
        {"question_id": "q3", "text": "아픈 곳은?", "multi": True},
        {"question_id": "q4", "text": "열은?", "choices": ["예", "아니오"]},
    ]

    kept = filter_questions(questions, limit=4)

    assert [q.get("multi", False) for q in kept] == [True, False, False, False]
    assert kept[3] == {"question_id": "q4", "text": "열은?", "choices": ["예", "아니오"]}


def test_questions_with_broken_choices_fall_back_to_a_free_answer():
    questions = [
        {"question_id": "q1", "text": "언제부터?", "choices": "오늘, 어제", "multi": True},
        {"question_id": "q2", "text": "어디가?", "choices": ["머리", 3, "", None]},
        {"question_id": "q3", "text": "기침은?", "choices": [], "extra": "x"},
    ]

    kept = filter_questions(questions)

    assert kept == [
        {"question_id": "q1", "text": "언제부터?"},
        {"question_id": "q2", "text": "어디가?", "choices": ["머리"]},
        {"question_id": "q3", "text": "기침은?"},
    ]


def test_next_questions_asks_the_model_for_multi():
    reply = json.dumps(
        {
            "questions": [
                {
                    "question_id": "q1",
                    "text": "함께 있는 증상은?",
                    "choices": ["오한", "기침"],
                    "multi": True,
                }
            ]
        }
    )
    p, client = provider(reply)

    qs = p.next_questions(["high_fever"])

    config = client.models.calls[0]["config"]
    item = config.response_json_schema["properties"]["questions"]["items"]
    assert item["properties"]["multi"] == {"type": "boolean"}
    assert "multi" in config.system_instruction
    assert qs == [
        {
            "question_id": "q1",
            "text": "함께 있는 증상은?",
            "choices": ["오한", "기침"],
            "multi": True,
        }
    ]


def test_explanation_never_says_diagnosis():
    assert "진단" not in sanitize_explanation("이 진단 결과에 따르면 감기 가능성이 높습니다.")


@pytest.mark.parametrize("bad", ["", "   "])
def test_explain_falls_back_when_empty(bad):
    p, _ = provider(bad)

    assert p.explain(["pneumonia"], ["high_fever"]).strip()


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_temporary_server_errors_are_retried(code):
    overloaded = errors.ServerError(
        code, {"error": {"code": code, "message": "temporary", "status": "UNAVAILABLE"}}
    )
    p, client = provider(overloaded, json.dumps({"symptoms": [], "emergency_suspected": False}))

    assert p.extract_symptoms("text").parsed and len(client.models.calls) == 2


def test_rate_limit_backoff_is_exponential(monkeypatch):
    sleeps = []
    monkeypatch.setattr("llm.gemini.time.sleep", sleeps.append)
    limited = errors.ClientError(
        429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}}
    )
    client = SimpleNamespace(
        models=FakeModels(
            [limited, limited, limited, json.dumps({"symptoms": [], "emergency_suspected": False})]
        )
    )
    p = GeminiProvider(client=client, model="m", vocab=VOCAB, retry_sleep=1.0)

    p.extract_symptoms("text")

    assert sleeps == [1.0, 2.0, 4.0]


def test_latency_excludes_retry_waits(monkeypatch):
    monkeypatch.setattr("llm.gemini.time.sleep", lambda s: None)
    # attempt 1 starts at 0 s and fails; attempt 2 runs from 100 s to 101.5 s
    clock = iter([0.0, 100.0, 101.5])
    monkeypatch.setattr("llm.gemini.time.perf_counter", lambda: next(clock))
    overloaded = errors.ServerError(
        503, {"error": {"code": 503, "message": "x", "status": "UNAVAILABLE"}}
    )
    p, _ = provider(overloaded, json.dumps({"symptoms": [], "emergency_suspected": False}))

    assert p.extract_symptoms("text").latency_s == 1.5


def test_prompt_lists_only_candidates_when_k_is_set():
    p, client = provider(json.dumps({"symptoms": [], "emergency_suspected": False}))
    p.candidate_k = 1

    p.extract_symptoms("기침이 나요")

    instruction = client.models.calls[0]["config"].system_instruction
    listed = {line.split(":")[0] for line in instruction.splitlines() if ":" in line}
    assert "cough" in listed and "high_fever" not in listed


def fallback_provider(*replies):
    client = SimpleNamespace(models=FakeModels(replies))
    p = GeminiProvider(
        client=client,
        model="primary",
        fallback_model="backup",
        vocab=VOCAB,
        max_retries=0,
        retry_sleep=0,
    )
    return p, client


def test_falls_back_to_the_second_model_on_quota_or_server_errors():
    limited = errors.ClientError(
        429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}}
    )
    p, client = fallback_provider(
        limited, json.dumps({"symptoms": [], "emergency_suspected": False})
    )

    result = p.extract_symptoms("text")

    assert [c["model"] for c in client.models.calls] == ["primary", "backup"]
    assert result.parsed and result.served_model == "backup"


def test_does_not_fall_back_on_client_mistakes():
    bad = errors.ClientError(
        400, {"error": {"code": 400, "message": "bad", "status": "INVALID_ARGUMENT"}}
    )
    p, client = fallback_provider(bad)

    with pytest.raises(errors.ClientError):
        p.extract_symptoms("text")
    assert [c["model"] for c in client.models.calls] == ["primary"]


def test_raises_when_both_models_fail():
    down = errors.ServerError(
        503, {"error": {"code": 503, "message": "x", "status": "UNAVAILABLE"}}
    )
    p, client = fallback_provider(down, down)

    with pytest.raises(errors.ServerError):
        p.extract_symptoms("text")
    assert [c["model"] for c in client.models.calls] == ["primary", "backup"]


# --- T30 follow-up C-3: emergency explanations only point to 119 or the ER ---

GENERAL_VISIT_WORDS = ("병원", "의원", "내원")


def test_emergency_explain_uses_the_emergency_instruction():
    p, client = provider("지금 바로 119에 연락하거나 가까운 응급실로 가세요.")

    p.explain(["심근경색"], ["chest_pain"], emergency=True)

    instruction = client.models.calls[0]["config"].system_instruction
    assert "119" in instruction and "응급실" in instruction


@pytest.mark.parametrize(
    "reply",
    [
        "심근경색일 수 있으니 가까운 병원에 가 보세요.",
        "동네 의원에 내원해 진료를 받으세요.",
        "",
    ],
)
def test_emergency_explanation_never_suggests_a_regular_visit(reply):
    p, _ = provider(reply)

    text = p.explain(["심근경색"], ["chest_pain"], emergency=True)

    assert "119" in text
    assert not any(w in text for w in GENERAL_VISIT_WORDS)


def test_non_emergency_explain_keeps_the_regular_instruction():
    p, client = provider("감기 가능성이 있습니다. 증상이 오래가면 병원 진료를 받으세요.")

    text = p.explain(["감기"], ["cough"])

    assert "병원" in text
    assert "응급실" not in client.models.calls[0]["config"].system_instruction


# --- 2026-11-15: labels instead of percentages ---


def test_explain_prompt_has_labels_and_no_numbers():
    p, client = provider("감기 가능성이 있습니다.")

    p.explain(["감기", "알레르기"], ["cough"], likelihoods=["high", "low"])

    prompt = client.models.calls[0]["contents"]
    assert "감기(가능성 높음)" in prompt and "알레르기(가능성 낮음)" in prompt
    assert not any(ch.isdigit() for ch in prompt)
    assert "숫자" in client.models.calls[0]["config"].system_instruction


@pytest.mark.parametrize("reply", ["감기 가능성이 72%입니다.", "확률 37.5 %", "약 50퍼센트"])
def test_explanation_with_a_percentage_falls_back(reply):
    p, _ = provider(reply)

    text = p.explain(["감기"], ["cough"], likelihoods=["high"])

    assert text == FALLBACK_EXPLANATION


# --- evidence (2026-12-11): each symptom comes with the input span it was read from ------------


def test_symptoms_keep_evidence_found_in_the_input():
    from llm.provider import sanitize_symptoms

    text = "어제부터  열이 나고\n기침이 심해요"
    items = [
        {"symptom_id": "high_fever", "evidence": "열이 나고"},
        {"symptom_id": "cough", "evidence": "열이 나고 기침이"},  # spacing differs: still found
    ]

    kept = sanitize_symptoms(items, {"high_fever", "cough"}, text)

    assert [(s.symptom_id, s.evidence) for s in kept] == [
        ("high_fever", "열이 나고"),
        ("cough", "열이 나고 기침이"),
    ]


def test_symptoms_whose_evidence_is_not_in_the_input_are_dropped_with_a_cause_code(caplog):
    from llm.provider import sanitize_symptoms

    text = "머리가 아프고 열이 나요"
    items = [
        {"symptom_id": "headache", "evidence": "머리가 아프고"},
        {"symptom_id": "cough", "evidence": "기침이 나요"},  # not in the input: hallucinated
        {"symptom_id": "high_fever"},  # no evidence
        {"symptom_id": "nausea", "evidence": "   "},
    ]
    dropped: dict = {}

    with caplog.at_level("INFO", logger="llm.provider"):
        kept = sanitize_symptoms(
            items, {"headache", "cough", "high_fever", "nausea"}, text, dropped=dropped
        )

    assert [s.symptom_id for s in kept] == ["headache"]
    assert dropped == {"evidence_not_in_input": 1, "evidence_missing": 2}
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "evidence_not_in_input" in logged and "evidence_missing" in logged
    assert "기침" not in logged and "머리" not in logged  # cause codes only, never text


def test_long_evidence_is_cut_to_30_characters():
    from llm.provider import EVIDENCE_MAX, sanitize_symptoms

    text = "가" * 10 + " 무릎이 아주 오래전부터 계속 쑤시고 걸을 때마다 더 아파서 힘들어요"
    ev = "무릎이 아주 오래전부터 계속 쑤시고 걸을 때마다 더 아파서 힘들어요"

    kept = sanitize_symptoms([{"symptom_id": "knee_pain", "evidence": ev}], {"knee_pain"}, text)

    assert EVIDENCE_MAX == 30
    assert kept[0].evidence == ev[:30] and ev[:30] in text


def test_without_text_evidence_is_not_checked():
    """Callers that have no input text (old cached results, other providers) keep working."""
    from llm.provider import sanitize_symptoms

    kept = sanitize_symptoms([{"symptom_id": "cough"}], {"cough"})

    assert [s.symptom_id for s in kept] == ["cough"] and kept[0].evidence is None


def test_extract_schema_and_prompt_ask_for_evidence():
    from llm.gemini import EXTRACT_INSTRUCTION, GeminiProvider

    provider = GeminiProvider.__new__(GeminiProvider)
    item = provider._extract_schema()["properties"]["symptoms"]["items"]

    assert item["properties"]["evidence"] == {"type": "string"}
    assert set(item["required"]) == {"symptom_id", "evidence"}
    assert "evidence" in EXTRACT_INSTRUCTION


# "잘 모르겠어요" chip (2026-12-11): a question answered with it is left out before extraction,
# so the symptom named in the question is never extracted (Gemini did so in 1 of 4 cases).
def test_dont_know_answers_are_dropped_before_extraction():
    from llm.provider import drop_dont_know_answers

    text = "설사나 구토가 있나요? → 잘 모르겠어요 / 증상이 언제부터 시작됐나요? → 1~2일 전"
    assert drop_dont_know_answers(text) == "증상이 언제부터 시작됐나요? → 1~2일 전"
    assert drop_dont_know_answers("열이 있나요? →  잘 모르겠어요 / 목이 아파요") == "목이 아파요"
    assert (
        drop_dont_know_answers("어지러운가요? → 잘 모르겠어요 / 숨이 찬가요? → 잘 모르겠어요") == ""
    )
    # free text and other answers stay as they are
    assert drop_dont_know_answers("잘 모르겠어요") == "잘 모르겠어요"
    assert drop_dont_know_answers("머리가 아파요 / 기침이 나요") == "머리가 아파요 / 기침이 나요"
    assert drop_dont_know_answers("기침이 있나요? → 잘 모르겠어요, 기침") == (
        "기침이 있나요? → 잘 모르겠어요, 기침"
    )


def test_gemini_skips_the_call_when_only_dont_know_answers_are_left(monkeypatch):
    from llm.gemini import GeminiProvider

    provider = GeminiProvider.__new__(GeminiProvider)
    monkeypatch.setattr(
        provider,
        "_generate",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")),
        raising=False,
    )
    provider.last_model = None

    result = provider.extract_symptoms("어지러운가요? → 잘 모르겠어요")

    assert result.symptoms == [] and result.parsed


def test_explain_instruction_names_only_the_listed_diseases():
    """v1.1.0 (Claude feedback 2-1): the explanation said "감기나 몸살과 비슷해 보이지만" while the
    list had no 감기. The prompt now keeps it to the diseases it was given."""
    from llm.gemini import EXPLAIN_INSTRUCTION

    assert "목록에 없는 질환" in EXPLAIN_INSTRUCTION
