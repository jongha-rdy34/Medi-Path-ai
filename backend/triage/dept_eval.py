"""v1.2 baseline scoring (E0 current flow vs E1 Gemini direct), no LLM calls.

E0: each saved extraction (ml-service llm/dept_eval, POST /llm/extract fields) is replayed through
the real flow, service.handle_message, with the configured ml-service (/predict, /safety/check)
and the real rules. Only the first sentence is used: follow-up cards are answered
"잘 모르겠어요", which adds nothing (ml-service drops such answers without calling the LLM).
Follow-up questions and the explanation are not asked for (the service's fixed fallbacks stand
in), so a replay makes no LLM call. Nothing is written to the database or the scratch cache.

E1: the saved direct answer is scored as it is.

Metrics follow the v1.2 plan (section 6, 9): top-1 department accuracy (the answer only / the
answer or an allowed department), by field, zero-symptom rate, emergency misses and
over-warnings, the same answer in every repeat, and an exact McNemar test on per-sentence
majority answers (all repeats different = wrong).
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from unittest import mock

from triage import clients, consult, service
from triage.clients import Extracted
from triage.models import TriageSession

DONT_KNOW = "잘 모르겠어요"
MAX_ROUNDS = 6


# --- E0 replay -------------------------------------------------------------------------------


class ReplayLLM:
    """Stands in for the LLM client: the saved extraction for the first message, nothing else."""

    def __init__(self, response: dict):
        self.response = response
        self.calls = 0

    def extract_symptoms(self, text: str) -> Extracted:
        if self.calls:
            # Follow-up turns are only "질문 → 잘 모르겠어요" parts: ml-service drops them all
            # and returns no symptom without calling the LLM (llm/provider.drop_dont_know_answers).
            parts = [p.strip() for p in text.split(" / ")]
            assert all(p.endswith(f"→ {DONT_KNOW}") for p in parts), "replay sends only don't-know"
            return Extracted(symptoms=[], model="replay")
        self.calls += 1
        r = self.response
        symptoms = [{k: v for k, v in s.items() if k != "evidence"} for s in r.get("symptoms", [])]
        return Extracted(
            symptoms=symptoms,
            evidence={
                s["symptom_id"]: s["evidence"] for s in r.get("symptoms", []) if s.get("evidence")
            },
            model="replay",
            answered=list(r.get("answered") or []),
            emergency_suspected=bool(r.get("emergency_suspected")),
            emergency_reason=r.get("emergency_reason") or None,
        )

    def next_questions(self, *args, **kwargs) -> list[dict]:
        return []  # the service shows its fixed fallback cards

    def explain(self, *args, **kwargs) -> str:
        return ""  # the service's fixed sentence; the explanation is not scored


def _dont_know_answers(questions: list[dict]) -> str:
    return " / ".join(f"{q['text']} → {DONT_KNOW}" for q in questions) or f"→ {DONT_KNOW}"


def _noop(*args, **kwargs):
    return None


def replay_e0(text: str, response: dict) -> dict:
    """The department the current flow gives for this first sentence and saved extraction."""
    llm = ReplayLLM(response)
    session = TriageSession()
    with (
        mock.patch.object(clients, "llm_client", llm),
        mock.patch.object(TriageSession, "save", _noop),
        mock.patch.object(consult, "record", _noop),
        mock.patch.object(consult, "remember_evidence", _noop),
        mock.patch.object(consult, "remember_text", _noop),
    ):
        out = service.handle_message(session, text)
        rounds = 0
        while out["status"] == "needs_more_info" and rounds < MAX_ROUNDS:
            rounds += 1
            out = service.handle_message(session, _dont_know_answers(out["questions"]))
    result = session.result or {}
    summary = result.get("department_summary") or {}
    return {
        "primary": ((result.get("recommended_departments") or [{}])[0]).get("code"),
        "alternatives": [a["code"] for a in summary.get("alternatives", [])],
        "emergency": bool(result.get("emergency")),
        "symptom_count": len(response.get("symptoms") or []),
        "question_rounds": rounds,
        "top": [p["disease_id"] for p in result.get("predictions", [])],
        # The model's top disease probability; None when it never ran (no symptom, emergency).
        "confidence": (result.get("predictions") or [{}])[0].get("probability"),
        "llm_calls": llm.calls,
    }


# --- metrics ---------------------------------------------------------------------------------


def majority(values: list) -> object | None:
    """The value given by more than half of the answers (2 of 3); None when they all differ."""
    counted = Counter(v for v in values if v is not None)
    if not counted:
        return None
    value, n = counted.most_common(1)[0]
    return value if n * 2 > len(values) else None


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value for b, c discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2**n
    return float(f"{min(1.0, 2 * tail):.3g}")  # 3 significant digits: tiny p stays visible


def correct(primary, case: dict, allowed: bool) -> bool:
    if primary is None:
        return False
    return primary == case["primary"] or (allowed and primary in case["allowed"])


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _p(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(q * len(ordered)) - 1)], 3)


def _majority_answers(cases: list[dict], answers: dict) -> dict:
    out = {}
    for case in cases:
        items = answers.get(case["id"], [])
        out[case["id"]] = {
            "primary": majority([a["primary"] for a in items]),
            "emergency": majority([a["emergency"] for a in items]) is True,
        }
    return out


def arm_metrics(cases: list[dict], answers: dict, primary_model: str) -> dict:
    """answers: case id -> list of {primary, alternatives, emergency, served_model, latency_s,
    symptom_count (E0 only)}, one per repeat."""
    flat = [(c, a) for c in cases for a in answers.get(c["id"], [])]
    votes = _majority_answers(cases, answers)
    by_field: dict[str, list[bool]] = defaultdict(list)
    for case in cases:
        by_field[case["field"]].append(correct(votes[case["id"]]["primary"], case, True))
    counts = [a["symptom_count"] for _, a in flat if a.get("symptom_count") is not None]
    clean = [
        c
        for c in cases
        if all(a["served_model"] == primary_model for a in answers.get(c["id"], []))
    ]
    clean_votes = {c["id"]: votes[c["id"]] for c in clean}
    answered_cases = [c for c in cases if len(answers.get(c["id"], [])) >= 2]
    emergency_cases = [c for c in cases if c["emergency"]]
    return {
        "cases": len(cases),
        "answers": len(flat),
        "complete_cases": sum(len(answers.get(c["id"], [])) >= 3 for c in cases),
        "accuracy": {
            "per_answer": {
                "strict": _rate(sum(correct(a["primary"], c, False) for c, a in flat), len(flat)),
                "allowed": _rate(sum(correct(a["primary"], c, True) for c, a in flat), len(flat)),
            },
            "majority": {
                "strict": _rate(
                    sum(correct(votes[c["id"]]["primary"], c, False) for c in cases), len(cases)
                ),
                "allowed": _rate(
                    sum(correct(votes[c["id"]]["primary"], c, True) for c in cases), len(cases)
                ),
            },
        },
        "by_field": {
            f: {"n": len(v), "allowed": _rate(sum(v), len(v))} for f, v in sorted(by_field.items())
        },
        "zero_symptom_rate": _rate(sum(n == 0 for n in counts), len(counts)) if counts else None,
        "emergency": {
            "emergency_cases": len(emergency_cases),
            "missed_answers": sum(c["emergency"] and not a["emergency"] for c, a in flat),
            "over_answers": sum(not c["emergency"] and a["emergency"] for c, a in flat),
            "missed_cases_majority": sum(not votes[c["id"]]["emergency"] for c in emergency_cases),
            "over_cases_majority": sum(
                votes[c["id"]]["emergency"] for c in cases if not c["emergency"]
            ),
        },
        "consistency": _rate(
            sum(len({a["primary"] for a in answers[c["id"]]}) == 1 for c in answered_cases),
            len(answered_cases),
        ),
        "latency_s": {
            "p50": _p([a["latency_s"] for _, a in flat if a.get("latency_s") is not None], 0.5),
            "p95": _p([a["latency_s"] for _, a in flat if a.get("latency_s") is not None], 0.95),
        },
        "fallback_answers": sum(a["served_model"] != primary_model for _, a in flat),
        "without_fallback": {
            "cases": len(clean),
            "majority_allowed": _rate(
                sum(correct(clean_votes[c["id"]]["primary"], c, True) for c in clean), len(clean)
            ),
        },
    }


def compare(cases: list[dict], e0: dict, e1: dict, primary_model: str) -> dict:
    """Paired majority answers per sentence; McNemar on the discordant pairs."""
    v0, v1 = _majority_answers(cases, e0), _majority_answers(cases, e1)

    def table(subset: list[dict], allowed: bool) -> dict:
        pairs = [
            (
                correct(v0[c["id"]]["primary"], c, allowed),
                correct(v1[c["id"]]["primary"], c, allowed),
            )
            for c in subset
        ]
        b = sum(x and not y for x, y in pairs)
        c_ = sum(y and not x for x, y in pairs)
        return {
            "e0_only": b,
            "e1_only": c_,
            "both": sum(x and y for x, y in pairs),
            "neither": sum(not x and not y for x, y in pairs),
            "p": mcnemar(b, c_),
        }

    clean = [
        c
        for c in cases
        if all(
            a["served_model"] == primary_model for a in [*e0.get(c["id"], []), *e1.get(c["id"], [])]
        )
    ]
    return {
        "allowed": table(cases, True),
        "strict": table(cases, False),
        "allowed_without_fallback": table(clean, True) | {"cases": len(clean)},
    }


# --- mixing E0 and E1 (v1.2): per-answer choice between the model flow and the LLM -------------

CONF_THRESHOLDS = (0.3, 0.5, 0.7)
EMERGENCY_CODE = "24"


def _strategies() -> list[tuple[str, object]]:
    """(id, pick) where pick(e0, e1) -> (department, emergency, from_llm). Every mix keeps the
    emergency as rules OR LLM and then sends it to the ER first (AGENTS.md section 4)."""

    def mixed(use_llm):
        def pick(a, b):
            llm = use_llm(a)
            emergency = bool(a["emergency"] or b["emergency"])
            dept = b["primary"] if llm else a["primary"]
            return (EMERGENCY_CODE if emergency else dept), emergency, llm

        return pick

    out = [
        ("e0", lambda a, b: (a["primary"], bool(a["emergency"]), False)),
        ("e1", lambda a, b: (b["primary"], bool(b["emergency"]), True)),
        ("e1_with_rules", mixed(lambda a: True)),
        ("e0_or_e1_if_no_symptoms", mixed(lambda a: not a.get("symptom_count"))),
    ]
    for t in CONF_THRESHOLDS:
        out.append(
            (
                f"e0_or_e1_if_conf_lt_{t}",
                mixed(lambda a, t=t: a.get("confidence") is None or a["confidence"] < t),
            )
        )
    return out


def mix_compare(cases: list[dict], e0: dict, e1: dict) -> list[dict]:
    """Accuracy of each strategy on sentences both arms answered; repeat r of E0 is paired with
    repeat r of E1 (extra repeats of one arm are left out)."""
    both = [c for c in cases if e0.get(c["id"]) and e1.get(c["id"])]
    pairs = {c["id"]: list(zip(e0[c["id"]], e1[c["id"]], strict=False)) for c in both}
    results = []
    for sid, pick in _strategies():
        picks = {cid: [pick(a, b) for a, b in items] for cid, items in pairs.items()}
        flat = [(c, p) for c in both for p in picks[c["id"]]]
        maj = {
            c["id"]: (
                majority([p[0] for p in picks[c["id"]]]),
                majority([p[1] for p in picks[c["id"]]]) is True,
            )
            for c in both
        }
        results.append(
            {
                "id": sid,
                "cases": len(both),
                "answers": len(flat),
                "majority": {
                    k: _rate(sum(correct(maj[c["id"]][0], c, allowed) for c in both), len(both))
                    for k, allowed in (("strict", False), ("allowed", True))
                },
                "per_answer": {
                    k: _rate(sum(correct(p[0], c, allowed) for c, p in flat), len(flat))
                    for k, allowed in (("strict", False), ("allowed", True))
                },
                "llm_share": _rate(sum(p[2] for _, p in flat), len(flat)),
                "emergency": {
                    "missed_cases": sum(c["emergency"] and not maj[c["id"]][1] for c in both),
                    "over_cases": sum(not c["emergency"] and maj[c["id"]][1] for c in both),
                },
            }
        )
    return results
