"""LLMProvider interface and provider-independent safety filters (T13, SPEC 3.1).

Code depends only on LLMProvider (extract_symptoms, next_questions, explain),
so Gemini and a local LoRA model (T52) are swapped by configuration.
"""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from triage.data import RISK_FACTORS

# data/mappings (T11). Containers mount it and set MAPPINGS_DIR (infra/docker-compose.yml).
MAPPINGS_DIR = Path(
    os.environ.get("MAPPINGS_DIR", Path(__file__).resolve().parents[2] / "data" / "mappings")
)
SYMPTOMS_CSV = MAPPINGS_DIR / "symptoms.csv"
SEVERITIES = ("mild", "moderate", "severe")

# Questions about risk factors (on hold, SPEC section 6) or identity are never asked.
BLOCKED_QUESTION_TERMS = (
    "성관계", "성 접촉", "성접촉", "배우자", "주사", "문신", "수혈",
    "가족력", "가족 중", "가족중", "부모님", "이름", "주소", "연락처", "전화번호", "주민",
)  # fmt: skip
FALLBACK_EXPLANATION = (
    "입력하신 증상을 바탕으로 가능성이 있는 질환과 진료과를 안내해 드렸습니다. "
    "증상이 심해지거나 오래가면 의료진에게 진료를 받으세요."
)
# Emergency results only point to 119 or the ER (T30 follow-up C-3, SPEC section 6).
EMERGENCY_EXPLANATION = (
    "위급할 수 있는 신호가 있습니다. 지금 바로 119에 연락하거나 가까운 응급실로 가세요."
)
# Words that suggest a regular (non-emergency) visit; never allowed in an emergency explanation.
GENERAL_VISIT_TERMS = ("병원", "의원", "내원", "외래", "진료를 받", "진료받")


# The screen sends follow-up answers as "질문 → 답 / 질문 → 답" (frontend/src/stores/answers.ts).
# A question answered "잘 모르겠어요" (on every card since 2026-12-11) says nothing about the
# symptom it names, but Gemini sometimes extracted it, so such parts never reach the extractor.
DONT_KNOW = "잘 모르겠어요"
_DONT_KNOW_PART = re.compile(r"→\s*" + re.escape(DONT_KNOW) + r"\s*$")


def drop_dont_know_answers(text: str) -> str:
    """Removes "질문 → 잘 모르겠어요" parts; free text and other answers stay as they are."""
    parts = text.split(" / ")
    kept = [p for p in parts if not _DONT_KNOW_PART.search(p)]
    return text if len(kept) == len(parts) else " / ".join(kept)


@dataclass(frozen=True)
class Symptom:
    symptom_id: str
    severity: str | None = None
    duration_days: int | None = None


@dataclass
class Extraction:
    symptoms: list[Symptom]
    emergency_suspected: bool = False
    emergency_reason: str | None = None
    parsed: bool = True
    served_model: str | None = None  # which model answered (primary or fallback)
    latency_s: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    raw: dict = field(default_factory=dict)


class LLMProvider(Protocol):
    def extract_symptoms(self, text: str) -> Extraction: ...

    def next_questions(self, symptom_ids: list[str]) -> list[dict]: ...

    def explain(
        self,
        disease_names: list[str],
        symptom_ids: list[str],
        emergency: bool = False,
        likelihoods: list[str] | None = None,
    ) -> str: ...


def load_symptom_dictionary(path: Path = SYMPTOMS_CSV) -> dict[str, str]:
    """symptom_id -> '한국어명 (동의어, ...)' for prompts, without risk factors."""
    with path.open(encoding="utf-8", newline="") as f:
        out = {}
        for r in csv.DictReader(f):
            if r["symptom_id"] in RISK_FACTORS:
                continue
            synonyms = [s for s in r["synonyms_ko"].split("|") if s]
            out[r["symptom_id"]] = r["name_ko"] + (f" ({', '.join(synonyms)})" if synonyms else "")
        return out


def sanitize_symptoms(items: list, allowed: set[str]) -> list[Symptom]:
    """Keep known, non-risk-factor ids once each; drop invalid severity/duration."""
    seen, out = set(), []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        sid = item.get("symptom_id")
        if sid not in allowed or sid in RISK_FACTORS or sid in seen:
            continue
        seen.add(sid)
        severity = item.get("severity") if item.get("severity") in SEVERITIES else None
        days = item.get("duration_days")
        days = days if isinstance(days, int) and not isinstance(days, bool) and days >= 0 else None
        out.append(Symptom(sid, severity, days))
    return out


def _clean_question(q: dict) -> dict:
    """Keep only contract fields (FollowUpQuestion, 0.5.0). Broken choices fall back to a free
    answer; multi is kept only when it is true and there is more than one choice to pick."""
    out = {"question_id": str(q.get("question_id", "")), "text": q["text"]}
    raw = q.get("choices")
    choices = (
        [c.strip() for c in raw if isinstance(c, str) and c.strip()]
        if isinstance(raw, list)
        else []
    )
    if choices:
        out["choices"] = choices
        if q.get("multi") is True and len(choices) > 1:
            out["multi"] = True
    return out


def filter_questions(questions: list, limit: int = 3) -> list[dict]:
    kept = []
    for q in questions if isinstance(questions, list) else []:
        text = q.get("text", "") if isinstance(q, dict) else ""
        if (
            isinstance(text, str)
            and text.strip()
            and not any(term in text for term in BLOCKED_QUESTION_TERMS)
        ):
            kept.append(_clean_question(q))
    return kept[:limit]


# Users see likelihood labels, never percentages (2026-11-15).
PERCENT = re.compile(r"\d+(?:\.\d+)?\s*(?:%|퍼센트|프로)")
LIKELIHOOD_KO = {"high": "가능성 높음", "medium": "가능성 보통", "low": "가능성 낮음"}


def sanitize_explanation(text: str) -> str:
    """The service gives guidance, not a diagnosis (SPEC section 6), and shows no percentages."""
    text = (text or "").strip()
    if not text or PERCENT.search(text):
        return FALLBACK_EXPLANATION
    return text.replace("진단", "판단")


def sanitize_emergency_explanation(text: str) -> str:
    """Keep the LLM text only if it points to 119 and suggests no regular visit."""
    text = sanitize_explanation(text)
    if "119" not in text or any(term in text for term in GENERAL_VISIT_TERMS):
        return EMERGENCY_EXPLANATION
    return text
