"""v1.2 E3 evaluation: department accuracy from saved extractions, no LLM call.

    python -m triage.v12_eval --out ../docs/perf/v1.2-e3

Same simple flow for every model, so they compare fairly:
- symptoms = the saved extraction (G1: v1.1 dictionary, G3: expanded draft)
- emergency = the safety rules (ml-service/safety, v1.2 rules included) OR the LLM's
  emergency_suspected; an emergency goes to 24 first
- no symptom -> 23 (가정의학과, the service default); otherwise the department with the largest
  summed disease probability
The backend's sentence rules (dental words, head injury, a named department) are NOT applied,
so E0 here is lower than the backend score (docs/perf/v1.2-baseline). Mixes with E1 (G2, the
LLM's department) pair repeat r with repeat r and keep the emergency as rules OR LLM.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from llm.dept_eval import cases as cases_mod
from llm.dept_eval.extract_report import _latest
from safety import red_flags
from triage.model import TriageModel
from triage.train_v12 import DEPT_CSV, MODELS_DIR, department, load_dept_map

REPO = Path(__file__).resolve().parents[2]
BASELINE = REPO / "docs/perf/v1.2-baseline"
G3 = REPO / "docs/perf/v1.2-g3"
V11_DEPT_CSV = REPO / "data/mappings/disease_department.csv"
EMERGENCY = "24"
NO_SYMPTOM = "23"
THRESHOLDS = (0.3, 0.5, 0.7)
REPS = 3  # answers per sentence in collect (default --reps)


def answer(row: dict, model, dept: dict[str, str]) -> dict:
    resp = row["response"]
    symptoms = resp.get("symptoms") or []
    ids = [s["symptom_id"] for s in symptoms]
    obs = [red_flags.Observation(s["symptom_id"], s.get("severity")) for s in symptoms]
    emergency = red_flags.check(obs).is_emergency or bool(resp.get("emergency_suspected"))
    code, share = (None, None)
    if ids:
        preds, _ = model.predict(ids, len(model.estimator.classes_))
        code, share = department(preds, dept)
    primary = EMERGENCY if emergency else (code or NO_SYMPTOM)
    return {"primary": primary, "emergency": emergency, "confidence": share,
            "symptom_count": len(ids)}  # fmt: skip


def answers(rows: list[dict], model, dept: dict[str, str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: (r["case_id"], r["rep"])):
        out[row["case_id"]].append(answer(row, model, dept))
    return dict(out)


def _majority(values: list):
    for v in dict.fromkeys(values):
        if values.count(v) * 2 > len(values):
            return v
    return None


def _correct(primary, case: dict, allowed: bool) -> bool:
    return primary is not None and (
        primary == case["primary"] or (allowed and primary in case["allowed"])
    )


def _strategies():
    """Candidate A (user decision 2026-12-24): E1's emergency only counts on answers where E1 was
    actually called. The "_ref_or_always" rows keep the earlier OR-with-E1-always for reference."""

    def mixed(use_llm, e1_emergency_always=False):
        def pick(a, b):
            llm = use_llm(a)
            emergency = bool(a["emergency"] or ((llm or e1_emergency_always) and b["emergency"]))
            dept = b["primary"] if llm else a["primary"]
            return (EMERGENCY if emergency else dept), emergency, llm

        return pick

    rules = [
        ("model_or_e1_if_no_symptoms", lambda a: not a["symptom_count"]),
        *[
            (f"model_or_e1_if_conf_lt_{t}",
             lambda a, t=t: a["confidence"] is None or a["confidence"] < t)
            for t in THRESHOLDS
        ],
    ]  # fmt: skip
    out = [
        ("model", lambda a, b: (a["primary"], a["emergency"], False)),
        ("e1_with_rules", mixed(lambda a: True)),
    ]
    out += [(sid, mixed(rule)) for sid, rule in rules]
    out += [(f"{sid}_ref_or_always", mixed(rule, e1_emergency_always=True)) for sid, rule in rules]
    return out


def coverage(cases: list[dict], model_answers: dict, e1: dict, reps: int) -> dict:
    """How many sentences were scored and how many answers each had (counts only, no ids)."""

    def hist(answers):
        counts: dict[str, int] = defaultdict(int)
        for c in cases:
            counts[str(len(answers.get(c["id"], [])))] += 1
        return dict(sorted(counts.items(), key=lambda kv: int(kv[0])))

    scored = [c for c in cases if model_answers.get(c["id"]) and e1.get(c["id"])]
    short = [
        c for c in scored
        if len(model_answers[c["id"]]) < reps or len(e1[c["id"]]) < reps
    ]  # fmt: skip
    return {
        "cases": len(cases),
        "scored": len(scored),
        "missing": len(cases) - len(scored),
        "short": len(short),
        "model_reps": hist(model_answers),
        "e1_reps": hist(e1),
    }


def mix_table(cases: list[dict], model_answers: dict, e1: dict) -> list[dict]:
    both = [c for c in cases if model_answers.get(c["id"]) and e1.get(c["id"])]
    pairs = {c["id"]: list(zip(model_answers[c["id"]], e1[c["id"]], strict=False)) for c in both}
    out = []
    for sid, pick in _strategies():
        picks = {cid: [pick(a, b) for a, b in items] for cid, items in pairs.items()}
        flat = [(c, p) for c in both for p in picks[c["id"]]]
        maj = {c["id"]: (_majority([p[0] for p in picks[c["id"]]]),
                         _majority([p[1] for p in picks[c["id"]]]) is True) for c in both}  # fmt: skip
        n = len(both) or 1
        out.append(
            {
                "id": sid,
                "cases": len(both),
                "answers": len(flat),
                "majority": {
                    "strict": sum(_correct(maj[c["id"]][0], c, False) for c in both) / n,
                    "allowed": sum(_correct(maj[c["id"]][0], c, True) for c in both) / n,
                },
                "per_answer_allowed": (
                    sum(_correct(p[0], c, True) for c, p in flat) / len(flat) if flat else 0.0
                ),
                "llm_share": sum(p[2] for _, p in flat) / len(flat) if flat else 0.0,
                "emergency_missed": sum(c["emergency"] and not maj[c["id"]][1] for c in both),
                "emergency_over": sum(not c["emergency"] and maj[c["id"]][1] for c in both),
            }
        )
    return out


def _v11_dept() -> dict[str, str]:
    with V11_DEPT_CSV.open(encoding="utf-8", newline="") as f:
        return {r["disease_id"]: r["department_code"] for r in csv.DictReader(f)}


def _e1(folder: Path) -> dict[str, list[dict]]:
    rows = [
        json.loads(line)
        for line in (folder / "responses.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    rows = [r for r in rows if r.get("arm") == "e1" and r.get("status") == "ok"]
    version = rows[-1]["version"] if rows else None
    out: dict[str, list[dict]] = defaultdict(list)
    for r in sorted(rows, key=lambda r: (r["case_id"], r["rep"])):
        if r["version"] == version:
            out[r["case_id"]].append(
                {"primary": r["response"]["primary"], "emergency": bool(r["response"]["emergency"])}
            )
    return dict(out)


NAMES = {
    "model": "모델만",
    "e1_with_rules": "E1 진료과 + 위급(규칙 OR LLM)",
    "model_or_e1_if_no_symptoms": "모델, 증상 0개면 E1",
    "model_or_e1_if_conf_lt_0.3": "**후보 A**: 모델, 진료과 확신 < 0.3이면 E1",
    "model_or_e1_if_conf_lt_0.5": "모델, 진료과 확신 < 0.5이면 E1",
    "model_or_e1_if_conf_lt_0.7": "모델, 진료과 확신 < 0.7이면 E1",
}
for _sid, _name in list(NAMES.items())[2:]:
    NAMES[f"{_sid}_ref_or_always"] = (
        f"(참고) {_name.replace('**후보 A**: ', '')}, E1 위급을 항상 OR"
    )


def _reps(hist: dict) -> str:
    return ", ".join(f"{k}회 {v}문장" for k, v in hist.items())


def render(results: dict[str, dict]) -> str:
    lines = [
        "# v1.2 E3: 재학습 모델 진료과 정확도 (개발용 50문장, LLM 호출 없음)",
        "",
        (
            "후보 A와 섞는 방식은 E1을 실제로 부른 응답에만 E1의 위급 판단을 더합니다(규칙 OR 호출한 "
            'E1). "(참고)" 행은 E1을 부르지 않은 응답에도 E1 위급을 더한 이전 방식입니다. '
            '"LLM이 고른 비율"은 E1 호출 비율입니다.'
        ),
        "",
    ]
    for run, body in results.items():
        cov, table = body["coverage"], body["table"]
        header = (
            "| 방식 | 다수결 (허용 과 포함) | 다수결 (정답만) | 응답별 (허용 과 포함) "
            "| LLM이 고른 비율 | 위급 놓침 / 과잉 (문장) |"
        )
        lines += [
            f"## {run}",
            "",
            (
                f"채점 문장 {cov['scored']} / {cov['cases']}. "
                f"문장별 응답 수: 모델 {_reps(cov['model_reps'])}; E1 {_reps(cov['e1_reps'])}."
            ),
        ]
        if cov["missing"] or cov["short"]:
            lines.append(
                f"\n> **경고**: 응답이 없어 빠진 문장 {cov['missing']}개, 3회가 안 되는 문장 "
                f"{cov['short']}개. 수집을 이어서 마친 뒤 다시 채점하세요."
            )
        lines += ["", header, "|---|---|---|---|---|---|"]
        for m in table:
            lines.append(
                f"| {NAMES[m['id']]} | {m['majority']['allowed']:.1%} | {m['majority']['strict']:.1%} "
                f"| {m['per_answer_allowed']:.1%} | {m['llm_share']:.1%} "
                f"| {m['emergency_missed']} / {m['emergency_over']} |"
            )
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage.v12_eval")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=cases_mod.DEV_CASES,
                        help="a file other than dev50.jsonl is private: counts only")  # fmt: skip
    parser.add_argument("--model", type=Path, default=MODELS_DIR / "v12-773-draft.joblib")
    parser.add_argument("--dept", type=Path, default=DEPT_CSV)
    parser.add_argument(
        "--baseline-model", type=Path, default=MODELS_DIR / "dropout-2026.11.0.joblib"
    )
    parser.add_argument("--e1-runs", type=Path, default=BASELINE, help="G2 (e1) folder")
    parser.add_argument("--g1-runs", default=str(BASELINE),
                        help="G1 (e0, v1.1 dictionary) folder for the current model, or none")  # fmt: skip
    parser.add_argument("--g3-runs", type=Path, nargs="+", default=[G3 / "k30", G3 / "k50"],
                        help="G3 (e0, expanded dictionary) folders for the new model")  # fmt: skip
    args = parser.parse_args(argv)
    private = args.cases.resolve() != cases_mod.DEV_CASES.resolve()
    cases = cases_mod.load(args.cases)
    e1 = _e1(args.e1_runs)
    runs = {}
    if args.g1_runs != "none":
        runs["E0-simple (v1.1 사전, 지금 모델 41종)"] = (
            Path(args.g1_runs),
            TriageModel.load(args.baseline_model),
            _v11_dept(),
        )
    new = TriageModel.load(args.model)
    dept = load_dept_map(args.dept)
    for folder in args.g3_runs:
        runs[f"E3 {folder.name} (확대 사전, 재학습)"] = (folder, new, dept)
    results = {}
    for name, (folder, model, dmap) in runs.items():
        _, rows = _latest(folder)
        model_answers = answers(rows, model, dmap)
        results[name] = {
            "coverage": coverage(cases, model_answers, e1, REPS),
            "table": mix_table(cases, model_answers, e1),
        }
    md = render(results)
    if private:  # aggregates only: no sentence, id or per-case answer is written
        md = md.replace(
            "(개발용 50문장, LLM 호출 없음)", f"(비공개 문장 {len(cases)}개, LLM 호출 없음)"
        )
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "e3.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (args.out / "e3.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
