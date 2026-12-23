"""Run the v1.1.0 / v1.1.1 regression cases (triage/regression_cases.py) through the real flow.

Each case goes through the same API views as the screen (create session, messages, result),
so the configured ml-service and LLM answer. Follow-up cards are answered as the case's `pick`
says, in the screen's format ("질문 → 답 / 질문 → 답", frontend/src/stores/answers.ts).

    python manage.py triage_regression --out ../docs/perf/regression-v1.1.0/before.json

Costs about 3-4 LLM calls per case. The input sentences are fixed test text, not user data.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.test import Client
from django.test.utils import override_settings

from triage.regression_cases import CASES

DONT_KNOW = "잘 모르겠어요"
SEPARATOR = " / "
# Stop a case that keeps asking: the loop this file is meant to catch (feedback 2-2).
MAX_ROUNDS = 6


def answer_cards(questions: list[dict], pick: list[str]) -> str:
    parts = []
    for q in questions:
        matched = [c for c in q.get("choices") or [] if any(p in c for p in pick)]
        if matched and not q.get("multi"):
            matched = matched[:1]
        parts.append(f"{q['text']} → {', '.join(matched) if matched else DONT_KNOW}")
    return SEPARATOR.join(parts) or DONT_KNOW


def check(expect: dict, out: dict) -> list[str]:
    """Names of the expectations that did not hold."""
    top = out["top"]
    failed = []
    if "top_any" in expect and not set(expect["top_any"]) & set(top):
        failed.append("top_any")
    if "top1_any" in expect and (not top or top[0] not in expect["top1_any"]):
        failed.append("top1_any")
    if "top_none" in expect and set(expect["top_none"]) & set(top):
        failed.append("top_none")
    if "symptoms_none" in expect and set(expect["symptoms_none"]) & set(out.get("symptoms", [])):
        failed.append("symptoms_none")
    if "department_any" in expect and out["department"] not in expect["department_any"]:
        failed.append("department_any")
    if "alternatives_all" in expect and not set(expect["alternatives_all"]) <= set(
        out.get("alternatives", [])
    ):
        failed.append("alternatives_all")
    if "emergency" in expect and out["emergency"] is not expect["emergency"]:
        failed.append("emergency")
    if (
        "max_question_turns" in expect
        and out["question_turns"] is not None
        and out["question_turns"] > expect["max_question_turns"]
    ):
        failed.append("max_question_turns")
    if not out["reached_result"]:
        failed.append("no_result")
    return failed


def run_case(client: Client, case: dict) -> dict:
    session = client.post("/api/triage/sessions", {}, content_type="application/json").json()
    url = f"/api/triage/sessions/{session['session_id']}"
    text, rounds, asked = case["text"], 0, []
    out = {"id": case["id"], "reached_result": False, "question_turns": None}
    while rounds <= MAX_ROUNDS:
        res = client.post(f"{url}/messages", {"text": text}, content_type="application/json")
        body = res.json()
        if res.status_code != 200:
            out["error"] = body.get("code", res.status_code)
            break
        if body["status"] == "result_ready":
            out["reached_result"] = True
            break
        rounds += 1
        asked.append(
            [
                q["text"] + (f" {q['choices']}" if q.get("choices") else "")
                for q in body["questions"]
            ]
        )
        text = answer_cards(body["questions"], case["pick"])
    out["question_turns"] = rounds
    out["questions"] = asked
    result = client.get(f"{url}/result").json() if out["reached_result"] else {}
    out["symptoms"] = [
        s["symptom_id"] for s in result.get("structured_symptoms", {}).get("symptoms", [])
    ]
    out["top"] = [p["disease_id"] for p in result.get("predictions", [])]
    out["top_ko"] = [
        f"{p['disease_name_ko']}({p['likelihood']})" for p in result.get("predictions", [])
    ]
    deps = result.get("recommended_departments") or [{}]
    out["department"] = deps[0].get("code")
    out["department_ko"] = deps[0].get("name_ko")
    summary = result.get("department_summary") or {}
    out["alternatives"] = [a["code"] for a in summary.get("alternatives", [])]
    out["emergency"] = bool(result.get("emergency"))
    out["explanation"] = result.get("explanation")
    out["failed"] = check(case.get("expect", {}), out)
    out["passed"] = not out["failed"]
    return out


class Command(BaseCommand):
    help = "Run the v1.1.0 / v1.1.1 regression cases against the configured ml-service and LLM."

    def add_arguments(self, parser):
        parser.add_argument("--out", help="write the results as JSON here")
        parser.add_argument("--only", nargs="*", help="case ids to run")

    def handle(self, *args, out=None, only=None, **options):
        cases = [c for c in CASES if not only or c["id"] in only]
        # The runner is one client: the per-minute limits would stop it after a few cases.
        with override_settings(
            RATE_LIMIT_SESSION_PER_MIN=0,
            RATE_LIMIT_IP_PER_MIN=0,
            RATE_LIMIT_GLOBAL_PER_MIN=0,
            ALLOWED_HOSTS=["testserver"],
        ):
            client = Client()
            results = []
            for case in cases:
                r = run_case(client, case)
                results.append(r)
                mark = "PASS" if r["passed"] else "FAIL " + ",".join(r["failed"])
                self.stdout.write(
                    f"{r['id']:<20} q={r['question_turns']} em={r['emergency']!s:<5} "
                    f"dep={r['department_ko']} top={r['top_ko']}  {mark}"
                )
        passed = sum(r["passed"] for r in results)
        self.stdout.write(f"passed {passed}/{len(results)}")
        if out:
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_text(
                json.dumps(
                    {"passed": passed, "total": len(results), "cases": results},
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
