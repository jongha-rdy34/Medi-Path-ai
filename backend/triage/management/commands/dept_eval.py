"""Score the v1.2 baseline run (E0 current flow vs E1 Gemini direct). Makes no LLM call.

    python manage.py dept_eval --runs ../ml-service/llm/dept_eval/runs/dev50

Reads <runs>/responses.jsonl and run.json written by `python -m llm.dept_eval collect`
(ml-service), replays every E0 answer through the real flow (needs ml-service at ML_SERVICE_URL
for /predict and /safety/check; no LLM key) and writes <out>/score.json and score.md.
Neither file contains a sentence: ids, department codes and counts only, so the locked set can
be scored the same way (--cases <path on your PC>).
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from triage import dept_eval
from triage.errors import ApiError

DEV_CASES = Path(settings.BASE_DIR).parent / "ml-service" / "llm" / "dept_eval" / "dev50.jsonl"
ARMS = ("e0", "e1")


def load_cases(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def latest_answers(rows: list[dict], arm: str) -> list[dict]:
    """The arm's successful answers for its latest version, one per (case, repeat)."""
    ok = [r for r in rows if r.get("arm") == arm and r.get("status") == "ok"]
    if not ok:
        return []
    version = ok[-1].get("version")
    picked: dict[tuple, dict] = {}
    for r in ok:
        if r.get("version") == version:
            picked[(r["case_id"], r["rep"])] = r
    return sorted(picked.values(), key=lambda r: (r["case_id"], r["rep"]))


def pct(v) -> str:
    return "-" if v is None else f"{v * 100:.1f}%"


class Command(BaseCommand):
    help = "Score v1.2 baseline answers (E0 replayed through the real flow, E1 as answered)."

    def add_arguments(self, parser):
        parser.add_argument("--runs", required=True, help="folder with responses.jsonl")
        parser.add_argument("--cases", default=str(DEV_CASES))
        parser.add_argument("--out", default=None, help="default: the runs folder")

    def handle(self, *args, runs, cases, out=None, **options):
        runs, cases_path = Path(runs), Path(cases)
        out = Path(out) if out else runs
        dev = cases_path.resolve() == DEV_CASES.resolve()
        case_list = load_cases(cases_path)
        by_id = {c["id"]: c for c in case_list}
        rows = [
            json.loads(line)
            for line in (runs / "responses.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        headers = json.loads((runs / "run.json").read_text(encoding="utf-8"))
        headers = headers if isinstance(headers, list) else [headers]

        answers: dict[str, dict[str, list]] = {}
        models: dict[str, str] = {}
        for arm in ARMS:
            picked = latest_answers(rows, arm)
            if not picked:
                continue
            unknown = sorted({r["case_id"] for r in picked} - set(by_id))
            if unknown:
                raise CommandError(f"answers for cases not in the case file: {', '.join(unknown)}")
            # The primary model of the run; without a header, the model that answered most.
            models[arm] = next(
                (h["model"] for h in reversed(headers) if h.get("arm") == arm and h.get("model")),
                Counter(r.get("served_model") for r in picked).most_common(1)[0][0],
            )
            per_case: dict[str, list] = {}
            for r in picked:
                if arm == "e0":
                    try:
                        got = dept_eval.replay_e0(by_id[r["case_id"]]["text"], r["response"])
                    except ApiError as exc:
                        raise CommandError(
                            f"ml-service not reachable at {settings.ML_SERVICE_URL} ({exc.code})"
                        ) from None
                else:
                    got = {k: r["response"][k] for k in ("primary", "alternatives", "emergency")}
                got |= {"served_model": r.get("served_model"), "latency_s": r.get("latency_s")}
                per_case.setdefault(r["case_id"], []).append(got)
            answers[arm] = per_case
            self.stdout.write(f"{arm}: {len(picked)} answers for {len(per_case)} cases")

        route = next((h.get("route") for h in reversed(headers) if h.get("route")), "")
        score = {
            "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "case_set": "dev50" if dev else "private",
            "route": route,
            "models": models,
            # Each arm on the sentences it answered; the pair only where both answered.
            "arms": {
                arm: dept_eval.arm_metrics([c for c in case_list if c["id"] in a], a, models[arm])
                for arm, a in answers.items()
            },
            "compare": (
                dept_eval.compare(
                    [c for c in case_list if c["id"] in answers["e0"] and c["id"] in answers["e1"]],
                    answers["e0"],
                    answers["e1"],
                    models["e0"],
                )
                if {"e0", "e1"} <= set(answers)
                else None
            ),
            # v1.2: per-answer mixes of the model flow (E0) and the LLM (E1), no LLM call.
            "mix": (
                dept_eval.mix_compare(case_list, answers["e0"], answers["e1"])
                if {"e0", "e1"} <= set(answers)
                else None
            ),
            "cases": [
                {
                    "id": c["id"],
                    "field": c["field"],
                    "primary": c["primary"],
                    "allowed": c["allowed"],
                    "emergency": c["emergency"],
                    **{
                        arm: {
                            "primary": [x["primary"] for x in a.get(c["id"], [])],
                            "emergency": [x["emergency"] for x in a.get(c["id"], [])],
                            "served_model": [x["served_model"] for x in a.get(c["id"], [])],
                            **(
                                {
                                    "symptoms": [x["symptom_count"] for x in a.get(c["id"], [])],
                                    "confidence": [x["confidence"] for x in a.get(c["id"], [])],
                                }
                                if arm == "e0"
                                else {}
                            ),
                        }
                        for arm, a in answers.items()
                    },
                }
                for c in case_list
            ],
        }
        out.mkdir(parents=True, exist_ok=True)
        (out / "score.json").write_text(
            json.dumps(score, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        (out / "score.md").write_text(self.report(score, dev), encoding="utf-8")
        self.stdout.write(f"wrote {out / 'score.json'} and {out / 'score.md'}")

    @staticmethod
    def report(score: dict, dev: bool) -> str:
        arms = score["arms"]
        names = {"e0": "E0 지금 방식", "e1": "E1 Gemini 직접"}
        gms = "GMS" in (score["route"] or "")
        lines = [
            "# v1.2 기준값 (E0 · E1)",
            "",
            (
                "개발용 50문장 결과입니다. 규칙을 고칠 때 보는 문장이라 일반화 성능이 아닙니다."
                if dev
                else "잠금용(비공개 파일) 결과입니다. 문장은 이 파일에 없습니다."
            ),
            f"모델: {score['models']} · 경로: {score['route'] or '-'}",
            "",
            "| 지표 | " + " | ".join(names[a] for a in arms) + " |",
            "|---|" + "---|" * len(arms),
        ]

        def row(label, fn):
            lines.append(f"| {label} | " + " | ".join(fn(m) for m in arms.values()) + " |")

        row("채점한 문장 / 3회 모두 응답", lambda m: f"{m['cases']} / {m['complete_cases']}")
        row("1순위 정확도, 다수결 (정답만)", lambda m: pct(m["accuracy"]["majority"]["strict"]))
        row(
            "1순위 정확도, 다수결 (허용 과 포함)",
            lambda m: pct(m["accuracy"]["majority"]["allowed"]),
        )
        row("1순위 정확도, 응답별 (정답만)", lambda m: pct(m["accuracy"]["per_answer"]["strict"]))
        row(
            "1순위 정확도, 응답별 (허용 과 포함)",
            lambda m: pct(m["accuracy"]["per_answer"]["allowed"]),
        )
        row("증상 0개 비율 (응답별)", lambda m: pct(m["zero_symptom_rate"]))
        row(
            "위급 놓침 (다수결 문장 / 응답)",
            lambda m: (
                f"{m['emergency']['missed_cases_majority']} / {m['emergency']['missed_answers']}"
            ),
        )
        row(
            "위급 과잉 (다수결 문장 / 응답)",
            lambda m: f"{m['emergency']['over_cases_majority']} / {m['emergency']['over_answers']}",
        )
        row("3회 답이 같은 비율", lambda m: pct(m["consistency"]))
        row(
            "LLM 응답 시간 p50 / p95 (초" + (", GMS 경유)" if gms else ")"),
            lambda m: f"{m['latency_s']['p50']} / {m['latency_s']['p95']}",
        )
        row("대체 모델 응답 수", lambda m: str(m["fallback_answers"]))
        row(
            "대체 모델 응답이 없는 문장의 다수결 정확도 (허용)",
            lambda m: (
                f"{pct(m['without_fallback']['majority_allowed'])} ({m['without_fallback']['cases']}문장)"
            ),
        )
        lines += ["", "## 분야별 다수결 정확도 (허용 과 포함)", ""]
        fields = next(iter(arms.values()))["by_field"]
        lines.append("| 분야 | 문장 | " + " | ".join(names[a] for a in arms) + " |")
        lines.append("|---|---|" + "---|" * len(arms))
        for f, v in fields.items():
            lines.append(
                f"| {f} | {v['n']} | "
                + " | ".join(pct(m["by_field"][f]["allowed"]) for m in arms.values())
                + " |"
            )
        if score["compare"]:
            lines += [
                "",
                "## 짝 비교 (문장별 3회 다수결, 셋 다 다르면 오답, McNemar 정확 검정)",
                "",
            ]
            lines.append("| 기준 | E0만 맞음 | E1만 맞음 | 둘 다 | 둘 다 틀림 | p |")
            lines.append("|---|---|---|---|---|---|")
            for key, label in (
                ("allowed", "허용 과 포함"),
                ("strict", "정답만"),
                ("allowed_without_fallback", "허용 과 포함, 대체 모델 응답 없는 문장"),
            ):
                t = score["compare"][key]
                lines.append(
                    f"| {label} | {t['e0_only']} | {t['e1_only']} | {t['both']} | {t['neither']} | {t['p']} |"
                )
        lines += Command.mix_report(score.get("mix"))
        return "\n".join(lines) + "\n"

    MIX_NAMES: ClassVar[dict[str, str]] = {
        "e0": "E0 그대로",
        "e1": "E1 그대로",
        "e1_with_rules": "E1 진료과 + 위급(규칙 OR LLM)",
        "e0_or_e1_if_no_symptoms": "E0, 증상 0개면 E1",
        "e0_or_e1_if_conf_lt_0.3": "E0, 모델 확신 < 0.3이면 E1",
        "e0_or_e1_if_conf_lt_0.5": "E0, 모델 확신 < 0.5이면 E1",
        "e0_or_e1_if_conf_lt_0.7": "E0, 모델 확신 < 0.7이면 E1",
    }

    @staticmethod
    def mix_report(mix: list[dict] | None) -> list[str]:
        if not mix:
            return []
        lines = [
            "",
            "## E0·E1 섞기 (같은 응답으로 다시 계산, LLM 호출 없음)",
            "",
            "섞는 방식은 모두 위급을 규칙 OR LLM으로 판정하고, 위급이면 응급의학과(24)로 보냅니다.",
            "",
            (
                "| 방식 | 다수결 (허용 과 포함) | 다수결 (정답만) | 응답별 (허용 과 포함) "
                "| LLM이 고른 비율 | 위급 놓침 / 과잉 (문장) |"
            ),
            "|---|---|---|---|---|---|",
        ]
        for m in mix:
            lines.append(
                f"| {Command.MIX_NAMES.get(m['id'], m['id'])} | {pct(m['majority']['allowed'])} "
                f"| {pct(m['majority']['strict'])} | {pct(m['per_answer']['allowed'])} "
                f"| {pct(m['llm_share'])} "
                f"| {m['emergency']['missed_cases']} / {m['emergency']['over_cases']} |"
            )
        return lines
