"""Session orchestration: extract -> merge -> red flags -> questions or result.

Raw text is passed to the LLM client and dropped; only structured symptoms
are kept (SPEC section 6). Emergency = rules OR LLM.

Sensitive diseases (data/mappings/sensitive_diseases.csv) are removed from the
user-facing Top-3 and from the explanation prompt, and the next ranks fill in.
They still count toward the department score. Whether one was hidden is not
recorded anywhere (response, DB or logs). /predict itself is unchanged.
"""

from __future__ import annotations

import logging
import re
import time

from django.conf import settings
from django.utils import timezone

from triage import clients, consult, mappings
from triage.errors import ApiError
from triage.http_clients import ServiceUnavailable
from triage.models import TriageSession

log = logging.getLogger("triage")

DISCLAIMER = (
    "이 결과는 의학적 진단이 아니며 참고용 안내입니다. 정확한 진단과 치료는 의료진에게 받으세요."
)
EMERGENCY_MESSAGE = "지금 바로 119에 전화하거나 가까운 응급실로 가세요."
MAX_QUESTION_TURNS = 1  # with symptoms: one round of follow-up questions, then the result
# Without any symptom (nothing in the dictionary matched, e.g. "잇몸이 부었어요"), questions used to
# repeat on every turn (v1.1.0 P0, Claude feedback 2-2). Hard cap on question rounds; after it,
# or when the answers were only "잘 모르겠어요", the result is built from what is known.
MAX_QUESTION_ROUNDS = 2
MIN_SYMPTOMS_FOR_RESULT = 3
ML_TOP_K = 10  # enough to refill Top-3 after hiding sensitive diseases
RETRY_MESSAGE = "증상 분석이 잠시 어렵습니다. 잠시 후 다시 시도해 주세요."
FALLBACK_QUESTIONS = [
    {
        "question_id": "q1",
        "text": "증상이 언제부터 시작됐나요?",
        "choices": ["오늘", "1~2일 전", "3일 이상"],
    },
    {
        "question_id": "q2",
        "text": "함께 있는 증상을 모두 골라 주세요.",
        "choices": ["기침", "콧물", "설사", "구토", "어지러움", "없음"],
        "multi": True,  # contract 0.5.0
    },
]
FALLBACK_EXPLANATION = (
    "입력하신 증상을 바탕으로 가능성이 있는 질환과 권장 진료과를 안내해 드렸습니다. "
    "증상이 심해지거나 오래가면 의료진에게 진료를 받으세요."
)
# Every candidate failed its rules or was a "낮음" candidate nothing backs (v1.1.0).
NO_DISEASE_EXPLANATION = (
    "입력하신 증상에 잘 맞는 질환을 이 서비스의 질환 목록에서 찾지 못해 질환은 보여 드리지 않습니다. "
    "{department} 진료를 권합니다. 증상이 심해지거나 오래가면 의료진에게 진료를 받으세요."
)
# Emergency results only point to 119 or the ER (T30 follow-up C-3).
EMERGENCY_EXPLANATION = (
    "위급할 수 있는 신호가 있습니다. 지금 바로 119에 연락하거나 가까운 응급실로 가세요."
)
# Shown under a disease that is rare in Korea (rare_in_korea.csv note_key).
RARE_NOTES = {
    "travel": (
        "국내에서는 드문 질환입니다. 최근 해외여행(특히 동남아·아프리카 등) 이력이 있다면 "
        "의료진에게 꼭 알려 주세요."
    ),
    "travel_or_border": (
        "국내에서는 드문 질환입니다. 최근 해외여행이나 휴전선 인근 지역(인천·경기·강원 북부) "
        "방문 이력이 있다면 의료진에게 꼭 알려 주세요."
    ),
}
GENERAL_VISIT_TERMS = ("병원", "의원", "내원", "외래", "진료를 받", "진료받")
# Result with no symptom: no disease is listed (contract 0.9.0) and a department that sees any
# complaint is recommended.
GENERAL_DEPARTMENT = "23"  # 가정의학과
NO_MODEL = "none"  # model_version when the model was not called
NO_SYMPTOM_REASON = "증상을 특정하기 어려워 여러 증상을 함께 살펴보는 가정의학과를 안내합니다."
NO_SYMPTOM_EXPLANATION = (
    "입력하신 내용만으로는 증상을 파악하기 어려워 가능성 있는 질환을 고르지 못했습니다. "
    "가까운 가정의학과에서 상담을 받아 보세요. 증상이 갑자기 심해지면 119에 연락하세요."
)
# TS_1 (v1.1.0): none of the 41 diseases is dental, so "잇몸이 부었어요" found no symptom and the
# questions repeated. Gum and tooth words go to 치과 at once, with no disease list. "이가" only at
# the start of a word: "아이가 아파요" is not dental. Checked on this turn's text in memory only.
DENTAL = re.compile(
    r"잇몸|치아|이빨|치통|충치|사랑니|어금니|앞니|송곳니|치주|치은|틀니|임플란트"
    r"|(?<![가-힣])이가\s*(?:[가-힣]+\s+)?(?:아프|아파|시리|시려|흔들|빠지|빠졌|부러|깨지|깨졌|욱신|썩)"
)
DENTAL_DEPARTMENT = "49"  # 치과
DENTAL_REASON = "잇몸이나 치아 증상은 치과에서 진료합니다."
DENTAL_EXPLANATION = (
    "잇몸이나 치아의 불편함은 이 서비스가 다루는 질환 목록에 없어 가능성 있는 질환은 보여 드리지 "
    "않습니다. 가까운 치과에서 진료를 받아 보세요. 얼굴이 크게 붓거나 숨쉬기 어렵거나 열이 높으면 "
    "응급실로 가세요."
)
# v1.1.1 (12/22: 17 of 96 consults found no symptom and ended at 가정의학과). With no symptom, a
# named department or an injury gets a department at once, like the dental check. Checked on this
# turn's text in memory only; nothing about it is stored. Longer names first (정형외과 before 외과);
# the short ones only as a whole word ("불안과" is not 안과).
NAMED_DEPARTMENTS = (
    ("정신건강의학과|정신과", "03"),
    ("소아청소년과|소아과", "11"),
    ("이비인후과", "13"),
    ("비뇨의학과|비뇨기과", "15"),
    ("재활의학과", "21"),
    ("가정의학과", "23"),
    ("산부인과", "10"),
    ("정형외과", "05"),
    ("신경외과", "06"),
    ("성형외과", "08"),
    ("피부과", "14"),
    ("신경과", "02"),
    ("(?<![가-힣])(?:안과)", "12"),
    ("(?<![가-힣])(?:내과)", "01"),
    ("(?<![가-힣])(?:외과)", "04"),
)
_NAMED = [(re.compile(p), code) for p, code in NAMED_DEPARTMENTS]
NAMED_REASON = "말씀하신 {name} 진료를 안내합니다."
NAMED_EXPLANATION = (
    "말씀하신 {name}을(를) 안내합니다. 증상을 함께 적어 주시면 가능성 있는 질환과 진료과를 더 "
    "자세히 안내해 드릴 수 있습니다. 증상이 갑자기 심해지면 119에 연락하세요."
)
INJURY = re.compile(
    r"넘어[지졌져진짐]|자빠|미끄러[지졌져진]|부딪|부딫|박았|박고|찧|다쳤|다친|다쳐|삐었|삐끗"
    r"|접질|골절|부러[지졌져진]|타박|베였|베인|찢어[지졌져진]"
)
CHILD = re.compile(r"아이|애기|아기|어린이|유아|\d+\s*살|딸|아들|우리\s*애")
HEAD = re.compile(r"머리|이마|뒤통수|정수리")
# 응급의료에 관한 법률 시행규칙 [별표 1] 1.가: 머리를 다친 뒤 구토, 의식 변화 (rule, not LLM alone).
HEAD_WARNING = re.compile(
    r"토해|토했|토하|토할|구토|게워|의식|정신(?:을|이)?\s*(?:잃|없|멍|혼미)|멍해|멍하|기절"
    r"|깨워도|반응이\s*없|축\s*늘어|경련|발작|횡설"
)
HEAD_WARNING_IDS = {"vomiting", "altered_sensorium", "coma"}
# An injury sentence often yields only the pain ("머리를 부딪쳤어요" -> headache). Those symptoms
# alone still take the injury route; any other symptom (열, 기침 ...) goes through the model.
INJURY_PAIN_IDS = frozenset(
    [
        "headache",
        "back_pain",
        "neck_pain",
        "joint_pain",
        "knee_pain",
        "hip_joint_pain",
        "muscle_pain",
        "swelling_joints",
        "movement_stiffness",
        "painful_walking",
        "stiff_neck",
        "bruising",
        "cramps",
        "muscle_weakness",
        "weakness_in_limbs",
    ]
)
HEAD_INJURY_REASON = "머리를 다친 뒤 구토나 의식 변화가 있습니다."
INJURY_DEPARTMENT, HEAD_INJURY_DEPARTMENT, CHILD_DEPARTMENT = "05", "06", "11"
INJURY_REASON = "넘어지거나 부딪혀 다친 곳은 정형외과에서 진료합니다."
HEAD_INJURY_DEPARTMENT_REASON = "머리를 다친 경우 신경외과에서 진료합니다."
# Head injury without a warning sign: 신경외과, and the signs that mean the ER (confirmed
# 2026-12-23 by the user: signs on a par with a brain hemorrhage emergency -> 응급실).
HEAD_INJURY_EXPLANATION = (
    "머리를 다친 경우는 이 서비스가 다루는 질환 목록에 없어 가능성 있는 질환은 보여 드리지 "
    "않습니다. 신경외과 진료를 권합니다. 다친 뒤에 심한 두통, 반복되는 구토, 의식이 흐려지거나 "
    "자꾸 처지고 졸림, 한쪽 팔다리에 힘이 빠지거나 저림, 말이 어눌해짐, 경련, 앞이 잘 보이지 "
    "않음 같은 증상이 나타나면 뇌출혈 같은 응급 상황일 수 있으니 바로 119에 연락하거나 응급실로 "
    "가세요."
)
INJURY_EXPLANATION = (
    "다친 곳은 이 서비스가 다루는 질환 목록에 없어 가능성 있는 질환은 보여 드리지 않습니다. "
    "{name} 진료를 권합니다. 심하게 붓거나 모양이 변했거나 움직이기 어렵거나, 머리를 다친 뒤 "
    "구토·의식 변화·심한 두통이 있으면 119에 연락하세요."
)


def named_department(text: str) -> str | None:
    """Department code the user asked for by name, or None."""
    return next((code for pattern, code in _NAMED if pattern.search(text)), None)


def head_injury_warning(text: str, symptoms: list[dict]) -> bool:
    """Head injury with vomiting or a change in consciousness in this turn (or known symptoms)."""
    if not (INJURY.search(text) and HEAD.search(text)):
        return False
    return bool(HEAD_WARNING.search(text)) or bool(
        HEAD_WARNING_IDS & {s["symptom_id"] for s in symptoms}
    )


# The screen sends answers as "질문 → 답 / 질문 → 답" and "잘 모르겠어요" when nothing was picked
# (frontend/src/stores/answers.ts). Same rule as ml-service llm/provider.drop_dont_know_answers.
DONT_KNOW = "잘 모르겠어요"
_DONT_KNOW_PART = re.compile(r"→\s*" + re.escape(DONT_KNOW) + r"\s*$")


def only_dont_know(text: str) -> bool:
    """True when every part of the message is a "잘 모르겠어요" answer (or the bare phrase)."""
    parts = [p.strip() for p in text.split(" / ")]
    return all(p == DONT_KNOW or _DONT_KNOW_PART.search(p) for p in parts)


def unavailable(exc: ServiceUnavailable) -> ApiError:
    # Cause code only; never the user's text (SPEC section 6).
    log.warning("triage_unavailable code=%s", exc.code)
    return ApiError(503, exc.code, RETRY_MESSAGE)


def emergency_notice(session: TriageSession) -> dict | None:
    if not session.emergency:
        return None
    return {
        "reasons": session.emergency_reasons,
        "message": EMERGENCY_MESSAGE,
        "call_number": "119",
    }


def structured(session: TriageSession) -> dict:
    return {"symptoms": session.symptoms}


def handle_message(session: TriageSession, text: str) -> dict:
    started = time.monotonic()
    # External calls first: if they fail, the session is left exactly as it was.
    try:
        extracted = clients.llm_client.extract_symptoms(text)
        known = {s["symptom_id"] for s in session.symptoms}
        merged = session.symptoms + [s for s in extracted.symptoms if s["symptom_id"] not in known]
        reasons = clients.safety_client.check(merged)
    except ServiceUnavailable as exc:
        raise unavailable(exc) from None
    session.symptoms = merged
    session.turns += 1
    consult.remember_evidence(session.id, extracted.evidence)
    consult.remember_text(session.id, text)

    if extracted.emergency_suspected and extracted.emergency_reason:
        reasons.append(extracted.emergency_reason)
    if head_injury_warning(text, session.symptoms):
        reasons.append(HEAD_INJURY_REASON)
    if reasons:
        session.emergency, session.emergency_reasons = True, reasons

    ready = (
        session.emergency
        or session.turns > MAX_QUESTION_TURNS
        or len(session.symptoms) >= MIN_SYMPTOMS_FOR_RESULT
    ) and bool(session.symptoms)
    # No symptom yet: ask again, but never more than MAX_QUESTION_ROUNDS rounds, and stop at
    # once when the user only answered "잘 모르겠어요" (asking again would get the same).
    give_up = not session.symptoms and (
        session.turns > MAX_QUESTION_ROUNDS or (session.turns > 1 and only_dont_know(text))
    )
    dental = not session.emergency and bool(DENTAL.search(text))
    # No symptom: a named department or an injury ends at once (v1.1.1); an emergency found by
    # the rules or the LLM ends at once at the ER instead of asking questions.
    ids = {s["symptom_id"] for s in session.symptoms}
    routed = None
    if not (session.emergency or dental):
        if not ids:
            routed = named_result(session, text) or injury_result(session, text)
        elif ids <= INJURY_PAIN_IDS:
            routed = injury_result(session, text)
    give_up = give_up or (session.emergency and not session.symptoms)
    common = {
        "session_id": str(session.id),
        "structured_symptoms": structured(session),
        "emergency": session.emergency,
        "emergency_notice": emergency_notice(session),
    }
    if ready or give_up or dental or routed:
        try:
            if routed:
                session.result = routed
            elif dental:
                session.result = dental_result(session)
            else:
                session.result = build_result(session) if ready else no_symptom_result(session)
        except ServiceUnavailable as exc:
            raise unavailable(exc) from None
        session.status = TriageSession.Status.RESULT_READY
        session.save()
        consult.record(
            session,
            llm_model=extracted.model,
            response_ms=round((time.monotonic() - started) * 1000),
        )
        return {
            "status": "result_ready",
            **common,
            "result_url": f"/api/triage/sessions/{session.id}/result",
        }

    session.save()
    ids = [s["symptom_id"] for s in session.symptoms]
    return {
        "status": "needs_more_info",
        **common,
        "questions": _questions(ids, extracted.answered),
    }


def _questions(ids: list[str], answered: list[str] | None = None) -> list[dict]:
    """Follow-up questions; `answered` (topic codes from this turn's extraction) are skipped."""
    try:
        return clients.llm_client.next_questions(ids, answered) or FALLBACK_QUESTIONS
    except ServiceUnavailable as exc:
        log.warning("questions_fallback code=%s", exc.code)
        return FALLBACK_QUESTIONS


# A number with % (or 퍼센트/프로) never reaches the user: the screen shows labels only.
PERCENT = re.compile(r"\d+(?:\.\d+)?\s*(?:%|퍼센트|프로)")


def _explain(
    names: list[str], ids: list[str], emergency: bool, likelihoods: list[str] | None = None
) -> str:
    fallback = EMERGENCY_EXPLANATION if emergency else FALLBACK_EXPLANATION
    try:
        text = clients.llm_client.explain(names, ids, emergency, likelihoods) or fallback
    except ServiceUnavailable as exc:
        log.warning("explain_fallback code=%s", exc.code)
        return fallback
    # Defense in depth: ml-service already filters, but never show a regular-visit hint
    # on an emergency result.
    if emergency and ("119" not in text or any(t in text for t in GENERAL_VISIT_TERMS)):
        return EMERGENCY_EXPLANATION
    if PERCENT.search(text):
        return fallback
    return text


def department_scores(ranked: list[tuple[str, float]]) -> dict[str, float]:
    """Sum of disease probabilities per primary department, hidden diseases included."""
    known = mappings.diseases()
    scores: dict[str, float] = {}
    for disease, probability in ranked:
        if disease in known:
            code = known[disease]["department_code"]
            scores[code] = scores.get(code, 0.0) + probability
    return scores


def recommend_department(ranked: list[tuple[str, float]], visible: list[str]) -> dict:
    known = mappings.diseases()
    scores = department_scores(ranked)
    code = max(scores, key=scores.get)
    name = mappings.departments()[code]
    reason = next(
        (known[d]["reason_ko"] for d in visible if known[d]["department_code"] == code),
        f"입력하신 증상에는 {name} 진료가 적합할 가능성이 높습니다.",
    )
    return {"code": code, "name_ko": name, "reason": reason}


def likelihood(probability: float) -> str:
    """Label shown instead of a percentage; uses the model probability (before any weight)."""
    if probability >= settings.LIKELIHOOD_HIGH:
        return "high"
    if probability >= settings.LIKELIHOOD_MEDIUM:
        return "medium"
    return "low"


def drop_negligible(shown: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Keep the first item; drop later ones that are "low" and below MIN_DISPLAY_PROB.
    Screen only: departments use the full ranking (department_scores)."""
    floor = settings.MIN_DISPLAY_PROB
    return shown[:1] + [(d, p) for d, p in shown[1:] if not (p < floor and likelihood(p) == "low")]


def screen_top3(
    ranked: list[tuple[str, float]], weight: float | None = None
) -> list[tuple[str, float]]:
    """On-screen Top-3: sensitive diseases hidden, diseases rare in Korea ordered by
    probability x RARE_DISEASE_WEIGHT. The returned probabilities are the model values;
    departments are computed from the full ranking elsewhere (department_scores)."""
    known = mappings.diseases()
    hidden = mappings.sensitive_disease_ids()
    rare = mappings.rare_diseases()
    weight = settings.RARE_DISEASE_WEIGHT if weight is None else weight
    candidates = [(d, p) for d, p in ranked if d in known and d not in hidden]
    return sorted(
        candidates, key=lambda dp: dp[1] * (weight if dp[0] in rare else 1.0), reverse=True
    )[:3]


ALT_DEPARTMENT_MIN = (
    0.1  # another department's probability sum needed to be shown as an alternative
)
SUMMARY_SYMPTOMS = 4  # symptom names in the department reason sentence


def symptom_evidence(ids: list[str]) -> list[dict]:
    """Symptom ids -> [{symptom_id, name_ko}] for the screen. Names only, never the user's words."""
    names = mappings.symptom_names()
    return [{"symptom_id": i, "name_ko": names[i]} for i in dict.fromkeys(ids) if i in names]


def department_summary(
    department: dict, symptoms: list[dict] | None = None, alternatives: list[str] | None = None
) -> dict:
    """The result screen's main block (v1.1.0): the department, alternatives and one reason.
    With symptoms the reason names them ("콧물·기침 증상은 내과 진료가 적합합니다.");
    otherwise it is the department's own reason (emergency, dental, no symptom)."""
    symptoms = (symptoms or [])[:SUMMARY_SYMPTOMS]
    names = mappings.departments()
    if symptoms:
        listed = "·".join(s["name_ko"] for s in symptoms)
        reason = f"{listed} 증상은 {department['name_ko']} 진료가 적합합니다."
    else:
        reason = department["reason"]
    return {
        "primary": {"code": department["code"], "name_ko": department["name_ko"]},
        "alternatives": [{"code": c, "name_ko": names[c]} for c in alternatives or []],
        "reason": reason,
        "symptoms": symptoms,
    }


def alternative_departments(ranked: list[tuple[str, float]], primary: str) -> list[str]:
    scores = department_scores(ranked)
    others = sorted((c for c in scores if c not in (primary, "24")), key=lambda c: -scores[c])
    return [c for c in others if scores[c] >= ALT_DEPARTMENT_MIN][:2]


EMERGENCY_DEPARTMENT = "24"


def caution_notice(visible: list[tuple[str, float]], ids: list[str]) -> dict | None:
    """Caution tier (v1.2, user decisions 2026-12-24): screen candidates in caution.csv whose
    probability is at least CAUTION_MIN_PROB and whose condition symptoms (if any) are present.
    Never called for an emergency: the emergency notice comes first and alone."""
    table = mappings.caution()
    present = set(ids)
    hits = [
        (d, table[d])
        for d, p in visible
        if d in table
        and p >= settings.CAUTION_MIN_PROB
        and (not table[d].condition_symptoms or table[d].condition_symptoms & present)
    ]
    if not hits:
        return None
    # urgent wins: only its text is shown, and its reasons come first (user decision 2026-12-24)
    level = "urgent" if any(row.level == "urgent" for _, row in hits) else "soon"
    hits.sort(key=lambda h: h[1].level != "urgent")  # stable: screen order within a level
    texts = mappings.caution_texts()
    common = texts["common"]["caution_urgent" if level == "urgent" else "caution"]
    keys = [row.guidance for _, row in hits if row.guidance]
    return {
        "level": level,
        "title": common["title_ko"],
        "message": common["body_ko"],
        "reasons": [
            {"disease_id": d, "reason": row.reason_ko, "advice": row.advice_ko or None}
            for d, row in hits
        ],
        "guidance": [
            {
                "key": key,
                "title": texts["guidance"][key]["title_ko"],
                "steps": texts["guidance"][key]["steps_ko"],
                "go_er": texts["guidance"][key]["go_er_ko"],
            }
            for key in dict.fromkeys(keys)
        ],
    }


def _result(session: TriageSession, **fields) -> dict:
    fields.setdefault(
        "department_summary", department_summary(fields["recommended_departments"][0])
    )
    fields.setdefault("caution", False)
    fields.setdefault("caution_notice", None)
    return {
        "session_id": str(session.id),
        "emergency": session.emergency,
        "emergency_notice": emergency_notice(session),
        **fields,
        "structured_symptoms": structured(session),
        "disclaimer": DISCLAIMER,
        "created_at": timezone.now().isoformat(),
    }


def emergency_department(session: TriageSession) -> dict:
    return {
        "code": "24",
        "name_ko": mappings.departments()["24"],
        "reason": session.emergency_reasons[0],
    }


def dental_result(session: TriageSession) -> dict:
    """Gum or tooth complaint (TS_1): 치과, no disease list (the model has no dental disease)."""
    return _result(
        session,
        predictions=[],
        order_adjusted=False,
        recommended_departments=[
            {
                "code": DENTAL_DEPARTMENT,
                "name_ko": mappings.departments()[DENTAL_DEPARTMENT],
                "reason": DENTAL_REASON,
            }
        ],
        explanation=DENTAL_EXPLANATION,
        model_version=NO_MODEL,
    )


def _department(code: str, reason: str) -> dict:
    return {"code": code, "name_ko": mappings.departments()[code], "reason": reason}


def named_result(session: TriageSession, text: str) -> dict | None:
    """The user named a department and no symptom was found: that department, no disease."""
    code = named_department(text)
    if code is None:
        return None
    department = _department(code, "")
    name = department["name_ko"]
    department["reason"] = NAMED_REASON.format(name=name)
    return _result(
        session,
        predictions=[],
        order_adjusted=False,
        recommended_departments=[department],
        explanation=NAMED_EXPLANATION.format(name=name),
        model_version=NO_MODEL,
    )


def injury_result(session: TriageSession, text: str) -> dict | None:
    """An injury and no symptom: 정형외과 (신경외과 for the head), 소아청소년과 as the
    alternative for a child. No disease (the model has none for injuries)."""
    if not INJURY.search(text):
        return None
    head = bool(HEAD.search(text))
    department = (
        _department(HEAD_INJURY_DEPARTMENT, HEAD_INJURY_DEPARTMENT_REASON)
        if head
        else _department(INJURY_DEPARTMENT, INJURY_REASON)
    )
    alternatives = [CHILD_DEPARTMENT] if CHILD.search(text) else []
    return _result(
        session,
        predictions=[],
        order_adjusted=False,
        recommended_departments=[department],
        department_summary=department_summary(department, alternatives=alternatives),
        explanation=(
            HEAD_INJURY_EXPLANATION
            if head
            else INJURY_EXPLANATION.format(name=department["name_ko"])
        ),
        model_version=NO_MODEL,
    )


def no_symptom_result(session: TriageSession) -> dict:
    """No symptom after the question cap: no disease and no model call. A general department,
    or the ER when the LLM alone flagged an emergency."""
    if session.emergency:
        department, explanation = emergency_department(session), EMERGENCY_EXPLANATION
    else:
        department = {
            "code": GENERAL_DEPARTMENT,
            "name_ko": mappings.departments()[GENERAL_DEPARTMENT],
            "reason": NO_SYMPTOM_REASON,
        }
        explanation = NO_SYMPTOM_EXPLANATION
    return _result(
        session,
        predictions=[],
        order_adjusted=False,
        recommended_departments=[department],
        explanation=explanation,
        model_version=NO_MODEL,
    )


def plausible(ranked: list[tuple[str, float]], symptoms: list[dict]) -> list[tuple[str, float]]:
    """Drop diseases whose required signs are all missing (disease_requirements.csv): the model
    learned e.g. hepatitis A from 복통 + 미열 alone. Used for the screen and the department, so a
    dropped disease (e.g. 뇌출혈 for a plain headache) never picks the department either. If
    nothing visible is left, the model ranking is kept as it was."""
    rules = mappings.disease_requirements()
    kept = [(d, p) for d, p in ranked if d not in rules or rules[d].met(symptoms)]
    return kept if screen_top3(kept) else ranked  # hidden diseases alone would leave no screen


def hide_low(
    disease: str, probability: float, rare: dict, supporting: dict[str, list[str]], ids: list[str]
) -> bool:
    """A "낮음" candidate is not shown when it is rare in Korea, or when the model says nothing
    the user gave backs it (v1.1.0: 말라리아, 치핵, 편두통 for 허리 통증). Without model backing
    (stub, older ml-service) only the rare-in-Korea part applies."""
    if likelihood(probability) != "low":
        return False
    if disease in rare:
        return True
    return bool(supporting) and not set(supporting.get(disease, [])) & set(ids)


def main_symptom_department(
    ids: list[str], predictions: list[dict]
) -> tuple[str, mappings.SymptomDepartment] | None:
    """The 주증상 (first symptom) and its department (symptom_department.csv), unless the top
    disease is at least "보통" and backed by that same symptom: then the model's department
    stays (e.g. 두통 + 콧물 + 기침 -> 감기 -> 내과). A disease with key signs
    (disease_requirements.csv) is backed only by one of them (v1.1.1: the training data backs
    migraine with 신물·소화불량, which sent reflux to 신경과)."""
    rule = mappings.symptom_departments().get(ids[0]) if ids else None
    if rule is None:
        return None
    if predictions:
        first = predictions[0]
        backed = ids[0] in {s["symptom_id"] for s in first["supporting_symptoms"]}
        key = mappings.disease_requirements().get(first["disease_id"])
        if key is not None:
            backed = backed and ids[0] in key.any_of | key.long_any_of
        if first["likelihood"] != "low" and backed:
            return None
    return ids[0], rule


def screen_candidates(
    ranked: list[tuple[str, float]], supporting: dict[str, list[str]], ids: list[str]
) -> tuple[list[tuple[str, float]], bool]:
    """The diseases on screen (after plausible()) and whether the rare-disease order notice
    shows. Also used by caution_floor_eval, so the floor is measured on the screen itself."""
    rare = mappings.rare_diseases()
    shown = [(d, p) for d, p in ranked if not hide_low(d, p, rare, supporting, ids)]
    top3 = screen_top3(shown)
    # Only the rare-disease weight counts as an adjustment: both orders already hide
    # sensitive diseases, so hiding is never revealed.
    order_adjusted = [d for d, _ in top3] != [d for d, _ in screen_top3(shown, weight=1.0)]
    visible = drop_negligible(top3)
    # No notice when the reordered rare disease is no longer on screen.
    return visible, order_adjusted and any(d in rare for d, _ in visible)


def build_result(session: TriageSession) -> dict:
    ids = [s["symptom_id"] for s in session.symptoms]
    version, ranked = clients.ml_client.predict(ids, top_k=ML_TOP_K)
    supporting = getattr(ranked, "supporting", {})  # before filtering: plausible() makes a list
    ranked = plausible(ranked, session.symptoms)
    known = mappings.diseases()
    rare = mappings.rare_diseases()
    visible, order_adjusted = screen_candidates(ranked, supporting, ids)
    predictions = [
        {
            "disease_id": d,
            "disease_name_ko": known[d]["disease_name_ko"],
            "probability": p,
            "likelihood": likelihood(p),
            "supporting_symptoms": symptom_evidence([i for i in supporting.get(d, []) if i in ids]),
        }
        | ({"note": RARE_NOTES[rare[d]]} if d in rare else {})
        for d, p in visible
    ]
    caution = None if session.emergency else caution_notice(visible, ids)
    texts = mappings.caution_texts()
    table = mappings.caution()
    for p in predictions:
        if p["disease_id"] in table and table[p["disease_id"]].name_notice:
            p["name_notice"] = texts["common"]["name_notice"]["body_ko"]
    if session.emergency:
        departments = [emergency_department(session)]
        summary = department_summary(departments[0])
    else:
        model_department = recommend_department(ranked, [d for d, _ in visible])
        main = main_symptom_department(ids, predictions)
        if main:
            rule = main[1]
            names = mappings.departments()
            departments = [{"code": rule.code, "name_ko": names[rule.code], "reason": rule.reason}]
            others = [*rule.alternatives, model_department["code"]]
        else:
            departments = [model_department]
            others = alternative_departments(ranked, model_department["code"])
        primary = departments[0]["code"]
        backing = [
            s["symptom_id"]
            for p in predictions
            if known[p["disease_id"]]["department_code"] == primary
            for s in p["supporting_symptoms"]
        ]
        lead = [main[0]] if main else []
        alternatives = [c for c in dict.fromkeys(others) if c not in (primary, "24")][:2]
        if caution and primary != EMERGENCY_DEPARTMENT:  # caution: the ER is always an option
            alternatives = [*alternatives[:1], EMERGENCY_DEPARTMENT]
        summary = department_summary(
            departments[0], symptom_evidence([*lead, *backing] or ids), alternatives
        )
    if not predictions:  # nothing left to explain by disease: say where to go instead
        explanation = (
            EMERGENCY_EXPLANATION
            if session.emergency
            else NO_DISEASE_EXPLANATION.format(department=departments[0]["name_ko"])
        )
    else:
        explanation = _explain(
            [p["disease_name_ko"] for p in predictions],
            ids,
            session.emergency,
            [p["likelihood"] for p in predictions],
        )
    return _result(
        session,
        predictions=predictions,
        order_adjusted=order_adjusted,
        recommended_departments=departments,
        department_summary=summary,
        explanation=explanation,
        model_version=version,
        caution=caution is not None,
        caution_notice=caution,
    )
