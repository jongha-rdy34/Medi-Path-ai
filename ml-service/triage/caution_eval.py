"""v1.2 caution floor table (user request 2026-12-24): no LLM call, saved G3 extractions.

    python -m triage.caution_eval --out ../docs/perf/v1.2-caution

Same simple flow as v12_eval: an answer whose emergency is on (rules OR the LLM's suspicion)
shows the emergency screen, so it never shows a caution. For the other answers, the model's top-3
diseases are checked against disease_department_reviewed.csv: a caution disease with probability
>= floor (and one of its condition symptoms, if it has any) turns the caution on. urgent wins when
both levels are on (the screen shows only the urgent text), so "soon" counts answers that show
the soon text.

There is no caution label in the sentences. "unrelated" is a proxy for a wrong caution: the
caution came only from diseases whose primary department is neither the sentence's answer nor an
allowed department.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from llm.dept_eval import cases as cases_mod
from llm.dept_eval.extract_report import _latest
from safety import red_flags
from triage.model import TriageModel
from triage.train_v12 import DEPT_CSV, MODELS_DIR
from triage.v12_eval import G3

FLOORS = (0.05, 0.1, 0.2)
LEVELS = ("urgent", "soon", "any")
TOP = 3


def load_table(path: Path = DEPT_CSV) -> dict[str, dict]:
    from triage.data import symptom_id_from_column

    with path.open(encoding="utf-8", newline="") as f:
        return {
            symptom_id_from_column(r["disease"]): {
                "level": r["caution_level"],
                "department": r["department_code"],
                "condition": frozenset(filter(None, r["condition_symptoms"].split("|"))),
            }
            for r in csv.DictReader(f)
            if r["caution"] == "Y"
        }


def rates(cases: list[dict], rows: list[dict], model, table: dict, floors=FLOORS) -> list[dict]:
    by_id = {c["id"]: c for c in cases}
    out = []
    for floor in floors:
        counts = {lv: {"on": 0, "unrelated": 0, "emergency_case": 0} for lv in LEVELS}
        answers = emergencies = 0
        for row in rows:
            case = by_id.get(row["case_id"])
            if case is None:
                continue
            resp = row["response"]
            symptoms = resp.get("symptoms") or []
            ids = [s["symptom_id"] for s in symptoms]
            obs = [red_flags.Observation(s["symptom_id"], s.get("severity")) for s in symptoms]
            answers += 1
            if red_flags.check(obs).is_emergency or resp.get("emergency_suspected"):
                emergencies += 1
                continue
            if not ids:
                continue
            top, _ = model.predict(ids, TOP)
            hits = [
                table[d] for d, p in top
                if d in table and p >= floor
                and (not table[d]["condition"] or table[d]["condition"] & set(ids))
            ]  # fmt: skip
            if not hits:
                continue
            ok = {case["primary"], *case["allowed"]}
            level = "urgent" if any(h["level"] == "urgent" for h in hits) else "soon"
            shown = [h for h in hits if h["level"] == level]
            for lv, group in ((level, shown), ("any", hits)):
                counts[lv]["on"] += 1
                counts[lv]["unrelated"] += all(h["department"] not in ok for h in group)
                counts[lv]["emergency_case"] += bool(case["emergency"])
        for lv in LEVELS:
            out.append({"floor": floor, "level": lv, "answers": answers,
                        "emergency_answers": emergencies, **counts[lv]})  # fmt: skip
    return out


NAMES = {"urgent": "urgent (즉시 확인)", "soon": "soon (빠른 진료)", "any": "둘 중 하나라도"}


def render(results: dict[str, list[dict]]) -> str:
    lines = [
        "# v1.2 주의 확률 하한별 켜짐 비율 (개발용 50문장, LLM 호출 없음)",
        "",
        (
            "응답 단위입니다. 위급 응답은 위급 화면이 먼저라 주의를 세지 않습니다. 주의 정답이 없으므로 "
            '"관련 없는 과"는 켜진 질환의 1순위 진료과가 정답·허용 진료과와 모두 다른 경우입니다. '
            '"위급 문장에서 켜짐"은 정답이 위급인데 위급으로 잡히지 않은 응답에서 주의가 켜진 수입니다.'
        ),
        "",
    ]
    for run, rows in results.items():
        lines += [
            f"## {run}",
            "",
            (
                "| 하한 | 단계 | 켜진 응답 | 켜진 비율 (전체 응답) | 관련 없는 과로 켜짐 "
                "| 위급 문장에서 켜짐 | 위급 응답 (제외) |"
            ),
            "|---|---|---|---|---|---|---|",
        ]
        for r in rows:
            share = r["on"] / r["answers"] if r["answers"] else 0.0
            lines.append(
                f"| {r['floor']} | {NAMES[r['level']]} | {r['on']} / {r['answers']} | {share:.1%} "
                f"| {r['unrelated']} / {r['on']} | {r.get('emergency_case', 0)} "
                f"| {r['emergency_answers']} |"
            )
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage.caution_eval")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=cases_mod.DEV_CASES)
    parser.add_argument("--model", type=Path, default=MODELS_DIR / "v12-773-draft.joblib")
    parser.add_argument("--g3-runs", type=Path, nargs="+", default=[G3 / "k30", G3 / "k50"])
    args = parser.parse_args(argv)
    cases = cases_mod.load(args.cases)
    model = TriageModel.load(args.model)
    table = load_table()
    results = {}
    for folder in args.g3_runs:
        _, rows = _latest(folder)
        results[folder.name] = rates(cases, rows, model, table)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "caution.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (args.out / "caution.md").write_text(render(results), encoding="utf-8")
    print(render(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
