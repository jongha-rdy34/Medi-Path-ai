"""LLMProvider interface and provider-independent safety filters (T13, SPEC 3.1).

Code depends only on LLMProvider (extract_symptoms, next_questions, explain),
so Gemini and a local LoRA model (T52) are swapped by configuration.
"""

from __future__ import annotations

import csv
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from triage.data import RISK_FACTORS

log = logging.getLogger(__name__)

# data/mappings (T11). Containers mount it and set MAPPINGS_DIR (infra/docker-compose.yml).
MAPPINGS_DIR = Path(
    os.environ.get("MAPPINGS_DIR", Path(__file__).resolve().parents[2] / "data" / "mappings")
)
SYMPTOMS_CSV = MAPPINGS_DIR / "symptoms.csv"
SEVERITIES = ("mild", "moderate", "severe")
# Evidence (2026-12-11): the input span each symptom was read from. Kept at most this long; the
# stored copy is masked first (privacy rule of 2026-12-11), and it is never sent to an LLM again.
EVIDENCE_MAX = 30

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


# Question topics the message already answered (v1.1.0, Claude feedback 2-2). Codes only: the
# question call learns what not to ask again without seeing any user text.
ANSWERED_TOPICS = {"onset": "시작 시점", "location": "부위", "severity": "정도"}


def sanitize_answered(items) -> list[str]:
    """Known topic codes, each once, in the given order; anything else is dropped."""
    out: list[str] = []
    for t in items if isinstance(items, list) else []:
        if isinstance(t, str) and t in ANSWERED_TOPICS and t not in out:
            out.append(t)
    return out


@dataclass(frozen=True)
class Symptom:
    symptom_id: str
    severity: str | None = None
    duration_days: int | None = None
    evidence: str | None = None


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
    # Symptoms left out because their evidence was missing or not in the input: cause -> count.
    dropped: dict = field(default_factory=dict)
    answered: list[str] = field(default_factory=list)  # ANSWERED_TOPICS codes


class LLMProvider(Protocol):
    def extract_symptoms(self, text: str) -> Extraction: ...

    def next_questions(
        self,
        symptom_ids: list[str],
        answered: list[str] | None = None,
        companions: list[str] | None = None,
    ) -> list[dict]: ...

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


# TS_3 (v1.1.0): plain drowsiness ("너무 졸려요") was extracted as altered_sensorium and sent the
# user to 119. A consciousness symptom whose evidence only says sleepy or tired becomes lethargy.
# Any sign of not waking, not responding or confusion keeps it (the emergency rule still fires):
# when in doubt, it stays an emergency (SPEC section 1: over-warning beats missing one).
CONSCIOUSNESS_IDS = ("altered_sensorium", "coma")
DROWSY_ONLY = re.compile(r"졸|잠이\s*(?:와|오|쏟아|많)|피곤|나른")
NOT_ONLY_DROWSY = re.compile(
    r"깨워|깨도|깨지|반응|의식|정신|혼미|횡설|헛소리|못\s*알아|못\s*일어|안\s*일어|기절|쓰러|대답|멍하|축\s*늘어"
)


def _is_plain_drowsiness(sid: str, evidence: str) -> bool:
    return (
        sid in CONSCIOUSNESS_IDS
        and bool(DROWSY_ONLY.search(evidence))
        and not NOT_ONLY_DROWSY.search(evidence)
    )


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


# v1.1.1: a severity or duration chip ("→ 매우 심함", "→ 1~2일 전") on a card that names a symptom
# came back as that symptom with the chip as its evidence (12/22 report: 4 symptoms from "매우
# 심함"). Such evidence cannot show which symptom the user has. "네" or wording that names the
# symptom ("의식이 흐려지거나") is not in these lists and is kept. Longest words first.
_SEVERITY_DURATION_WORDS = sorted(
    [
        "매우",
        "아주",
        "너무",
        "많이",
        "조금",
        "약간",
        "살짝",
        "꽤",
        "정말",
        "엄청",
        "극심한",
        "극심",
        "심각한",
        "심각",
        "심하게",
        "심함",
        "심한",
        "심해요",
        "심해",
        "심하다",
        "보통",
        "중간",
        "중등도",
        "가벼운",
        "가벼움",
        "가볍게",
        "경미한",
        "경미",
        "참을만함",
        "참을만",
        "견딜만함",
        "견딜만",
        "참기힘든",
        "참기힘듦",
        "힘든",
        "힘듦",
        "정도",
        "통증",
        "아픔",
        "일상생활",
        "생활",
        "가능한",
        "가능",
        "지장을주는",
        "지장이",
        "지장",
        "불편함",
        "불편한",
        "불편",
        "오늘",
        "어제",
        "그제",
        "며칠",
        "일주일",
        "주일",
        "이상",
        "이하",
        "이내",
        "지난주",
        "한달",
        "개월",
        "시간",
        "시작됨",
        "시작",
        "지속됨",
        "지속",
        "됨",
        "전부터",
        "부터",
        "전",
        "째",
        "일",
        "주",
        "달",
        "분",
    ],
    key=len,
    reverse=True,
)
_SEVERITY_DURATION = re.compile("|".join(map(re.escape, _SEVERITY_DURATION_WORDS)) + r"|\d+")
_LEFTOVER = re.compile(r"[\s~\-.,·/()→>?!]+|[을를이가은는에의도로함임요다게한]")


def is_severity_or_duration_only(evidence: str) -> bool:
    """True when the evidence has only severity or duration words (and particles)."""
    rest = _SEVERITY_DURATION.sub("", _squash(evidence))
    return bool(evidence.strip()) and not _LEFTOVER.sub("", rest)


def sanitize_symptoms(
    items: list, allowed: set[str], text: str | None = None, dropped: dict | None = None
) -> list[Symptom]:
    """Keep known, non-risk-factor ids once each; drop invalid severity/duration.

    With `text`, every symptom must quote its evidence: a span of the input (compared with all
    whitespace removed, so spacing differences do not matter). A symptom without evidence, or
    whose evidence is not in the input, is dropped as a likely hallucination. Only the cause
    code is logged and counted in `dropped`, never the text."""
    seen, out = set(), []
    haystack = _squash(text) if text is not None else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        sid = item.get("symptom_id")
        if sid not in allowed or sid in RISK_FACTORS or sid in seen:
            continue
        evidence = item.get("evidence")
        evidence = evidence.strip() if isinstance(evidence, str) else ""
        if haystack is not None:
            cause = (
                "evidence_missing"
                if not evidence
                else "evidence_not_in_input"
                if _squash(evidence) not in haystack
                else "evidence_severity_only"
                if is_severity_or_duration_only(evidence)
                else None
            )
            if cause:
                log.info("symptom_dropped cause=%s", cause)
                if dropped is not None:
                    dropped[cause] = dropped.get(cause, 0) + 1
                continue
        if _is_plain_drowsiness(sid, evidence) and "lethargy" in allowed:
            log.info("symptom_relabelled cause=plain_drowsiness")
            sid = "lethargy"
            if sid in seen:
                continue
        seen.add(sid)
        severity = item.get("severity") if item.get("severity") in SEVERITIES else None
        days = item.get("duration_days")
        days = days if isinstance(days, int) and not isinstance(days, bool) and days >= 0 else None
        out.append(Symptom(sid, severity, days, evidence[:EVIDENCE_MAX] or None))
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
