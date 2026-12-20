"""GeminiProvider (T13). SDK: google-genai, https://github.com/googleapis/python-genai

- Structured output: response_mime_type="application/json" + response_json_schema
  (README "Pydantic Model Schema support"). A symptom_id enum of all 128 ids is
  rejected by the API (400 INVALID_ARGUMENT; 100 ids pass, anyOf split also
  fails, checked 2026-11-11), so ids are enforced by the prompt dictionary
  (risk factors excluded) and sanitize_symptoms() after parsing.
- Auth: GEMINI_API_KEY. In the cloud session a dummy value is enough; the
  network proxy injects the real key header.
- Free-tier data may be used by Google (SPEC 3.1): send no personal data.
"""

from __future__ import annotations

import json
import logging
import math
import os
import time

from google import genai
from google.genai import errors, types

from llm.candidates import select_candidates
from llm.provider import (
    ANSWERED_TOPICS,
    EMERGENCY_EXPLANATION,
    FALLBACK_EXPLANATION,
    LIKELIHOOD_KO,
    Extraction,
    drop_dont_know_answers,
    filter_questions,
    load_symptom_dictionary,
    sanitize_answered,
    sanitize_emergency_explanation,
    sanitize_explanation,
    sanitize_symptoms,
)
from triage.data import RISK_FACTORS

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.1-flash-lite"
log = logging.getLogger(__name__)

SERVER_DEADLINE_MIN_S = 10
MIN_ATTEMPT_S = 3.0  # do not start a model call with less time than this left in a budget  # Gemini API minimum for X-Server-Timeout
RETRYABLE = (429, 500, 502, 503, 504)  # quota and temporary server errors


class LlmTimeout(Exception):
    """A Gemini call ran past the time limit (T30 follow-up C-1). Logged as cause=timeout."""

    code = "timeout"


def is_timeout(exc: BaseException) -> bool:
    """httpx / httpx2 raise a subclass of `TimeoutException` when HttpOptions.timeout is exceeded
    (google-genai 3.1.0, _api_client._HTTPX_TRANSIENT_EXC; the SDK does not retry by default).
    Matched by class name so neither HTTP library becomes a direct dependency."""
    return isinstance(exc, TimeoutError) or any(
        c.__name__ == "TimeoutException" for c in type(exc).__mro__
    )


EXTRACT_INSTRUCTION = """너는 증상 안내 서비스의 증상 구조화 도우미다. 진단을 하지 않는다.
사용자가 한국어로 쓴 증상 문장에서, 아래 사전에 있는 증상만 골라 symptom_id로 돌려준다.
- 문장에 실제로 나온 증상만 고른다. 추측해서 더하지 않는다.
- 증상마다 evidence에 그 증상의 근거가 된 부분을 입력 문장에서 고치지 말고 그대로 복사한다. 이어진 한 부분만 짧게(30자 이내) 복사하고, 말줄임표(...)로 여러 부분을 잇지 않는다. 근거를 문장에서 찾을 수 없으면 그 증상은 고르지 않는다.
- 같은 뜻이면 사전의 동의어를 참고해 가장 가까운 하나를 고른다.
- "심하다", "참을 수 없다" 같은 표현이 있으면 severity를 severe로, 기간이 나오면 duration_days(오늘=0)를 채운다.
- 보호자가 아이나 가족의 증상을 적은 문장("5살 아이가 열이 나요")도 그 사람의 증상으로 똑같이 고른다.
- 열: "열이 나요"처럼 정도 표현이 없거나 "열이 높다"이면 high_fever, "열이 조금", "미열", "약간 열"처럼 낮다고 말했을 때만 mild_fever를 고른다.
- answered에는 문장이 이미 답한 질문 항목만 넣는다: 언제부터인지 나오면("어제부터", "며칠째", "2주 전부터") onset, 아픈 부위가 나오면 location, 아픈 정도가 나오면 severity.
- 가슴 통증, 호흡곤란, 의식 저하, 한쪽 마비, 피를 토함처럼 위급할 수 있으면 emergency_suspected를 true로 하고 이유를 짧게 쓴다.
- 단순히 졸리거나 피곤한 것("너무 졸려요", "잠이 쏟아져요")은 의식 저하가 아니다. lethargy(또는 fatigue)로 고르고 altered_sensorium·coma는 고르지 않으며 그것만으로 emergency_suspected를 true로 하지 않는다. 깨워도 반응이 없거나, 정신이 혼미하거나, 횡설수설하면 altered_sensorium(또는 coma)이다.
- 성 접촉, 주사·수혈 경로, 가족력 같은 위험 요인은 문장에 있어도 추출하지 않는다.
- 이름, 주소, 연락처 같은 개인정보는 다루지 않는다.

증상 사전 (symptom_id: 한국어명 (동의어)):
{dictionary}"""

QUESTIONS_INSTRUCTION = """너는 증상 안내 서비스의 추가 질문 도우미다. 진단을 하지 않는다.
이미 파악한 증상을 보고, 가능성 있는 질환을 가리는 데 도움이 되는 짧은 한국어 질문을 최대 3개 만든다.
발생 시점, 부위, 정도, 동반 증상을 묻는다. 선택지가 자연스러우면 choices를 붙인다.
"이미 답한 항목"에 있는 것은 다시 묻지 않는다. 이미 파악한 증상이 있는지도 다시 묻지 않는다.
"함께 확인할 증상"이 있으면 동반 증상을 묻는 질문의 선택지에 그 증상을 쉬운 말로 넣는다.
증상을 사용자가 말한 것보다 더 약하게(예: 열 → 미열) 또는 더 강하게 바꿔 부르지 않는다. 열의 정도는 이름을 붙이지 말고 체온이 38도 이상인지 묻는다.
함께 있는 증상처럼 여러 개를 함께 고를 수 있는 질문만 multi를 true로 한다. 나머지는 하나만 고르는 질문이다.
성 접촉, 주사·수혈 경로, 가족력, 이름·주소·연락처는 절대 묻지 않는다."""

EXPLAIN_INSTRUCTION = """너는 증상 안내 서비스의 설명 도우미다. "진단"이라는 말을 쓰지 않는다.
가능성 있는 질환과 사용자의 증상을 보고, 일반인이 이해할 쉬운 한국어 2~3문장으로 설명한다.
확정적으로 말하지 말고, 언제 진료를 받아야 하는지 덧붙인다.
"가능성 있는 질환"에 적힌 질환만 말한다. 목록에 없는 질환 이름(감기, 몸살 등)은 비교하거나 예로 들 때도 쓰지 않는다.
확률이나 퍼센트 같은 숫자는 쓰지 않는다. 질환 옆의 가능성 단계(높음·보통·낮음)만 참고한다."""

EMERGENCY_EXPLAIN_INSTRUCTION = """너는 증상 안내 서비스의 응급 안내 도우미다. "진단"이라는 말을 쓰지 않는다.
사용자의 증상에 위급할 수 있는 신호가 있다. 쉬운 한국어 2문장으로 쓴다.
첫 문장은 위급할 수 있는 이유를 짧게, 둘째 문장은 "지금 바로 119에 연락하거나 가까운 응급실로 가세요"라고 안내한다.
119와 응급실 외의 방문(일반 병원, 의원, 외래 진료, 내원)은 권하지 않는다. 기다려 보라는 말도 하지 않는다."""


class GeminiProvider:
    def __init__(
        self,
        client=None,
        model: str | None = None,
        vocab: dict[str, str] | None = None,
        max_retries: int = 3,
        retry_sleep: float = 20.0,
        fallback_model: str | None = None,
        candidate_k: int | None = None,
        timeout_s: float | None = None,
        extract_timeout_s: float | None = None,
        extract_budget_s: float | None = None,
    ):
        self.client = client or genai.Client()
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        # ADR 0001: on 429/5xx from the primary model, try the fallback (429: at once; 5xx: after
        # the retries; timeout: at once).
        self.fallback_model = fallback_model or os.environ.get("GEMINI_FALLBACK_MODEL") or None
        # None = full dictionary (T13 baseline); an int = only the k most relevant lines (T30).
        env_k = os.environ.get("LLM_CANDIDATE_K")
        self.candidate_k = (
            candidate_k if candidate_k is not None else (int(env_k) if env_k else None)
        )
        self.vocab = {
            k: v for k, v in (vocab or load_symptom_dictionary()).items() if k not in RISK_FACTORS
        }
        self.max_retries = max_retries
        self.retry_sleep = retry_sleep
        # Per-call time limit (None = SDK default). On timeout the next model is tried at once.
        self.timeout_s = timeout_s
        # Symptom extraction is the one call the result cannot do without, so it gets a longer
        # limit per model call and an overall budget for primary + fallback (2026-12-08).
        self.extract_timeout_s = extract_timeout_s
        self.extract_budget_s = extract_budget_s
        self.clock = time.monotonic

    def _generate(
        self,
        contents: str,
        config: types.GenerateContentConfig,
        fallback_on_timeout: bool = True,
        timeout_s: float | None = None,
        budget_s: float | None = None,
    ):
        """Returns the response. Sets self.last_latency_s (successful attempt only)
        and self.last_model (the model that answered).

        timeout_s: limit per model call (default self.timeout_s). budget_s: limit for all
        attempts together; each call gets min(timeout_s, what is left), and the next model is
        tried only if at least MIN_ATTEMPT_S is left."""
        models = [self.model] + ([self.fallback_model] if self.fallback_model else [])
        limit = timeout_s if timeout_s is not None else self.timeout_s
        deadline = self.clock() + budget_s if budget_s else None
        for i, model in enumerate(models):
            call_limit = limit
            if deadline is not None:
                remaining = deadline - self.clock()
                if remaining < MIN_ATTEMPT_S:
                    raise LlmTimeout()
                call_limit = min(limit, remaining) if limit else remaining
            try:
                return self._generate_with(
                    model,
                    contents,
                    self._with_limit(config, call_limit),
                    has_next=i < len(models) - 1,
                )
            except LlmTimeout as exc:
                if i == len(models) - 1 or not fallback_on_timeout:
                    raise
                cause = exc.code
            except errors.APIError as exc:
                if exc.code not in RETRYABLE or i == len(models) - 1:
                    raise
                cause = exc.code
            if deadline is not None and deadline - self.clock() < MIN_ATTEMPT_S:
                raise LlmTimeout()  # no time left in the budget for the fallback model
            # Cause only, never the prompt (SPEC section 6).
            log.warning("llm_fallback from=%s to=%s cause=%s", model, models[i + 1], cause)
        raise RuntimeError("unreachable")

    @staticmethod
    def _with_limit(config: types.GenerateContentConfig, limit_s: float | None):
        if not limit_s:
            return config
        # Client-side limit only. The SDK would also send X-Server-Timeout = the same value,
        # and Gemini rejects deadlines under 10 s (400), so the server deadline stays >= 10 s.
        # google-genai 3.1.0 _api_client.populate_server_timeout_header keeps a preset header.
        server_deadline = str(max(SERVER_DEADLINE_MIN_S, math.ceil(limit_s)))
        return config.model_copy(
            update={
                "http_options": types.HttpOptions(
                    timeout=int(limit_s * 1000), headers={"X-Server-Timeout": server_deadline}
                )
            }
        )

    def _generate_with(
        self,
        model: str,
        contents: str,
        config: types.GenerateContentConfig,
        has_next: bool = False,
    ):
        for attempt in range(self.max_retries + 1):
            start = time.perf_counter()
            try:
                response = self.client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                self.last_latency_s = time.perf_counter() - start
                self.last_model = model
                return response
            except errors.APIError as exc:
                if exc.code not in RETRYABLE or attempt == self.max_retries:
                    raise
                if exc.code == 429 and has_next:
                    raise  # per-minute quota: the next model answers sooner than a retry here
                time.sleep(self.retry_sleep * 2**attempt)  # exponential backoff
            except Exception as exc:
                if is_timeout(exc):
                    raise LlmTimeout() from exc  # no retry on a slow model: go to the next one
                raise
        raise RuntimeError("unreachable")

    def _extract_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "symptoms": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "symptom_id": {"type": "string"},
                            "severity": {"type": "string", "enum": ["mild", "moderate", "severe"]},
                            "duration_days": {"type": "integer", "minimum": 0},
                            "evidence": {"type": "string"},
                        },
                        "required": ["symptom_id", "evidence"],
                    },
                },
                "answered": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(ANSWERED_TOPICS)},
                },
                "emergency_suspected": {"type": "boolean"},
                "emergency_reason": {"type": "string"},
            },
            "required": ["symptoms", "emergency_suspected"],
        }

    def extract_symptoms(self, text: str) -> Extraction:
        text = drop_dont_know_answers(text)
        if not text.strip():  # only "잘 모르겠어요" answers: nothing to extract
            return Extraction(symptoms=[], served_model=self.last_model)
        ids = (
            sorted(self.vocab)
            if self.candidate_k is None
            else sorted(select_candidates(text, self.vocab, self.candidate_k))
        )
        dictionary = "\n".join(f"{k}: {self.vocab[k]}" for k in ids)
        config = types.GenerateContentConfig(
            system_instruction=EXTRACT_INSTRUCTION.format(dictionary=dictionary),
            response_mime_type="application/json",
            response_json_schema=self._extract_schema(),
            temperature=0,
        )
        response = self._generate(
            text, config, timeout_s=self.extract_timeout_s, budget_s=self.extract_budget_s
        )
        latency = self.last_latency_s  # excludes retry waits
        usage = getattr(response, "usage_metadata", None)
        tokens = {
            "prompt_tokens": getattr(usage, "prompt_token_count", 0) or 0,
            "output_tokens": getattr(usage, "candidates_token_count", 0) or 0,
        }
        try:
            data = json.loads(response.text or "")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return Extraction(
                symptoms=[], parsed=False, latency_s=latency, served_model=self.last_model, **tokens
            )
        dropped: dict = {}
        return Extraction(
            symptoms=sanitize_symptoms(data.get("symptoms"), set(self.vocab), text, dropped),
            dropped=dropped,
            answered=sanitize_answered(data.get("answered")),
            emergency_suspected=bool(data.get("emergency_suspected")),
            emergency_reason=data.get("emergency_reason") or None,
            latency_s=latency,
            raw=data,
            served_model=self.last_model,
            **tokens,
        )

    def next_questions(
        self,
        symptom_ids: list[str],
        answered: list[str] | None = None,
        companions: list[str] | None = None,
    ) -> list[dict]:
        names = [self.vocab.get(s, s).split(" (")[0] for s in symptom_ids]
        prompt = "파악한 증상: " + ", ".join(names)
        topics = [ANSWERED_TOPICS[t] for t in sanitize_answered(answered)]
        if topics:
            prompt += "\n이미 답한 항목(다시 묻지 말 것): " + ", ".join(topics)
        extra = [self.vocab[c].split(" (")[0] for c in companions or [] if c in self.vocab]
        if extra:  # symptom names only (TS_2); disease names never reach the question prompt
            prompt += "\n함께 확인할 증상: " + ", ".join(extra)
        config = types.GenerateContentConfig(
            system_instruction=QUESTIONS_INSTRUCTION,
            response_mime_type="application/json",
            response_json_schema={
                "type": "object",
                "properties": {
                    "questions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "question_id": {"type": "string"},
                                "text": {"type": "string"},
                                "choices": {"type": "array", "items": {"type": "string"}},
                                "multi": {"type": "boolean"},
                            },
                            "required": ["question_id", "text"],
                        },
                    }
                },
                "required": ["questions"],
            },
            temperature=0.2,
        )
        response = self._generate(prompt, config)
        try:
            questions = json.loads(response.text or "").get("questions", [])
        except (ValueError, AttributeError):
            return []
        return filter_questions(questions)

    def explain(
        self,
        disease_names: list[str],
        symptom_ids: list[str],
        emergency: bool = False,
        likelihoods: list[str] | None = None,
    ) -> str:
        names = [self.vocab.get(s, s).split(" (")[0] for s in symptom_ids]
        if likelihoods:  # labels only; probabilities never go into the prompt
            disease_names = [
                f"{d}({LIKELIHOOD_KO[lab]})" if lab in LIKELIHOOD_KO else d
                for d, lab in zip(disease_names, likelihoods, strict=False)
            ]
        config = types.GenerateContentConfig(
            system_instruction=EMERGENCY_EXPLAIN_INSTRUCTION if emergency else EXPLAIN_INSTRUCTION,
            temperature=0.3,
        )
        prompt = f"가능성 있는 질환: {', '.join(disease_names)}\n증상: {', '.join(names)}"
        try:
            # The explanation is optional text: on timeout show the default sentence at once
            # rather than waiting for the fallback model (quota and 5xx errors still fall back).
            response = self._generate(prompt, config, fallback_on_timeout=False)
        except LlmTimeout:
            return EMERGENCY_EXPLANATION if emergency else FALLBACK_EXPLANATION
        if emergency:
            return sanitize_emergency_explanation(response.text)
        return sanitize_explanation(response.text)
