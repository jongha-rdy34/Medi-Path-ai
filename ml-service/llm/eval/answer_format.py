"""Which follow-up answer text extracts best? (2026-12-10, multi-answer screen)

The screen now lets the user answer several follow-up questions and sends them as one message.
This compares ways of turning the answers into that message, on the same extractor the
service uses (GeminiProvider, LLM_CANDIDATE_K from the environment):

  answers     only the chosen options joined with ", "      (what one-tap chips sent before)
  qa          "question answer / question answer", unanswered questions left out
  qa_unknown  like qa, but unanswered questions are sent as "question 모름"
  qa_arrow    "question → answer / ...", unanswered left out
  qa_labeled  "질문: question 답: answer / ...", unanswered left out

A case passes when every expected symptom is extracted (an any-of group counts once) and no
forbidden one is. The forbidden lists catch negative answers ("아니오", "없음") and unanswered
questions turning into symptoms. Cases are fictional; no personal data is sent.

Usage (from ml-service/):
    python -m llm.eval.answer_format            # writes llm/eval/results/answer-format.json
Responses are cached in llm/eval/.cache/ like llm.eval.run.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from llm.eval.run import MIN_SLEEP_S, RESULTS_DIR, CachedExtractor, make_provider

FORMATS = ("answers", "qa", "qa_unknown", "qa_arrow", "qa_labeled")
RESPIRATORY = ["cough", "runny_nose", "phlegm", "throat_irritation", "congestion"]

# Each question: (text, answer or None for unanswered). Answers of a multi question are a list.
CASES: list[dict] = [
    {
        "id": "fever_resp_yes",
        "qa": [
            ("두통은 언제 시작됐나요?", "2~3일 됨"),
            ("통증은 어느 정도인가요?", "일상생활이 불편할 정도"),
            ("기침이나 콧물 같은 호흡기 증상이 함께 있나요?", "예"),
        ],
        "expect_any": [["cough", "runny_nose"]],
        "forbid": [],
    },
    {
        "id": "fever_resp_no",
        "qa": [
            ("두통은 언제 시작됐나요?", "오늘 시작됨"),
            ("통증은 어느 정도인가요?", "참을 만한 정도"),
            ("기침이나 콧물 같은 호흡기 증상이 함께 있나요?", "아니오"),
        ],
        "expect_any": [],
        "forbid": RESPIRATORY,
    },
    {
        "id": "fever_resp_skipped",
        "qa": [
            ("두통은 언제 시작됐나요?", "2~3일 됨"),
            ("통증은 어느 정도인가요?", None),
            ("기침이나 콧물 같은 호흡기 증상이 함께 있나요?", None),
        ],
        "expect_any": [],
        "forbid": RESPIRATORY,
    },
    {
        "id": "gi_diarrhoea",
        "qa": [("설사나 구토가 있나요?", "설사"), ("배의 어느 쪽이 가장 아픈가요?", "배꼽 주위")],
        "expect_any": [["diarrhoea"]],
        "forbid": ["vomiting"],
    },
    {
        "id": "gi_both",
        "qa": [("설사나 구토가 있나요?", "둘 다"), ("배의 어느 쪽이 가장 아픈가요?", None)],
        "expect_any": [["diarrhoea"], ["vomiting"]],
        "forbid": [],
    },
    {
        "id": "gi_none",
        "qa": [("설사나 구토가 있나요?", "없음"), ("배의 어느 쪽이 가장 아픈가요?", "윗배")],
        "expect_any": [],
        "forbid": ["diarrhoea", "vomiting"],
    },
    {
        "id": "multi_companions",
        "qa": [
            ("함께 있는 증상을 모두 골라 주세요.", ["오한", "근육통"]),
            ("열은 언제부터 났나요?", "어제"),
        ],
        "expect_any": [["chills"], ["muscle_pain"]],
        "forbid": ["cough", "runny_nose"],
    },
    {
        "id": "knee_walk_no_swelling",
        "qa": [
            ("언제 더 아픈가요?", "걸을 때"),
            ("무릎이 부었나요?", "아니오"),
        ],
        "expect_any": [["painful_walking"]],
        "forbid": ["swelling_joints"],
    },
    {
        "id": "nausea_yes_dizzy_skipped",
        "qa": [("메스꺼움이 있나요?", "예"), ("어지러움이 있나요?", None)],
        "expect_any": [["nausea"]],
        "forbid": ["dizziness"],
    },
    {
        "id": "cough_not_phlegm",
        "qa": [("기침이나 가래가 있나요?", "기침"), ("열이 있나요?", None)],
        "expect_any": [["cough"]],
        "forbid": ["phlegm", "high_fever", "mild_fever"],
    },
    {
        "id": "chills_not_fever",
        "qa": [("열이나 오한이 있나요?", "오한"), ("목이 아픈가요?", "아니오")],
        "expect_any": [["chills"]],
        "forbid": ["high_fever", "mild_fever", "throat_irritation"],
    },
    {
        "id": "rash_itch_yes",
        "qa": [("가려운가요?", "예"), ("발진이 퍼지고 있나요?", "아니오")],
        "expect_any": [["itching"]],
        "forbid": [],
    },
]


# "잘 모르겠어요" is on every card (2026-12-11). It must not turn the symptom named in the
# question into an extracted symptom. Run: python -m llm.eval.answer_format --dont-know
DONT_KNOW = "잘 모르겠어요"
DONT_KNOW_CASES: list[dict] = [
    {
        "id": "dk_diarrhea_vomit",
        "qa": [("설사나 구토가 있나요?", DONT_KNOW), ("증상이 언제부터 시작됐나요?", "1~2일 전")],
        "expect_any": [],
        "forbid": ["diarrhoea", "vomiting", "nausea"],
    },
    {
        "id": "dk_companions_multi",
        "qa": [
            ("함께 있는 증상을 모두 골라 주세요.", [DONT_KNOW]),
            ("열이 몇 도까지 올랐나요?", "38도 이상"),
        ],
        "expect_any": [["high_fever", "mild_fever"]],
        "forbid": ["cough", "runny_nose", "diarrhoea", "vomiting", "dizziness"],
    },
    {
        "id": "dk_resp_mixed",
        "qa": [
            ("기침이나 콧물 같은 호흡기 증상이 함께 있나요?", DONT_KNOW),
            ("배의 어느 쪽이 가장 아픈가요?", "윗배"),
        ],
        "expect_any": [["abdominal_pain", "stomach_pain", "belly_pain"]],
        "forbid": RESPIRATORY,
    },
    {
        "id": "dk_all_unknown",
        "qa": [
            ("가슴이 답답하거나 숨이 찬가요?", DONT_KNOW),
            ("어지러움이 있나요?", DONT_KNOW),
        ],
        "expect_any": [],
        "forbid": ["chest_pain", "breathlessness", "dizziness"],
    },
]


def _answer(a) -> str:
    return ", ".join(a) if isinstance(a, list) else a


def compose(qa: list[tuple[str, object]], fmt: str) -> str:
    """The screen uses qa_arrow (frontend/src/stores/answers.ts, chosen from this comparison)."""
    if fmt == "answers":
        return ", ".join(_answer(a) for _, a in qa if a)
    pair = {
        "qa": "{q} {a}",
        "qa_unknown": "{q} {a}",
        "qa_arrow": "{q} → {a}",
        "qa_labeled": "질문: {q} 답: {a}",
    }[fmt]
    parts = []
    for question, a in qa:
        if a:
            parts.append(pair.format(q=question, a=_answer(a)))
        elif fmt == "qa_unknown":
            parts.append(pair.format(q=question, a="모름"))
    return " / ".join(parts)


def judge(case: dict, got: set[str]) -> dict:
    missing = [g for g in case["expect_any"] if not got & set(g)]
    wrong = sorted(got & set(case["forbid"]))
    return {"pass": not missing and not wrong, "missing": missing, "forbidden_found": wrong}


def main(argv: list[str] | None = None) -> int:
    import sys

    dont_know = "--dont-know" in (sys.argv[1:] if argv is None else argv)
    cases = DONT_KNOW_CASES if dont_know else CASES
    formats = ("qa_arrow",) if dont_know else FORMATS  # qa_arrow is what the screen sends
    cached = CachedExtractor(make_provider("gemini", None))
    rows, totals = [], dict.fromkeys(formats, 0)
    for case in cases:
        for fmt in formats:
            text = compose(case["qa"], fmt)
            if not text:
                rows.append({"case": case["id"], "format": fmt, "text": "", "skipped": True})
                continue
            extraction, called = cached.extract(text)
            got = {s.symptom_id for s in extraction.symptoms}
            verdict = judge(case, got)
            totals[fmt] += verdict["pass"]
            rows.append(
                {"case": case["id"], "format": fmt, "text": text, "got": sorted(got), **verdict}
            )
            print(
                f"{case['id']:<26} {fmt:<11} {'PASS' if verdict['pass'] else 'FAIL'} {sorted(got)}"
            )
            if called:
                time.sleep(MIN_SLEEP_S)
    summary = {fmt: f"{totals[fmt]}/{len(cases)}" for fmt in formats}
    print(summary)
    out = Path(RESULTS_DIR) / ("answer-dont-know.json" if dont_know else "answer-format.json")
    out.write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
