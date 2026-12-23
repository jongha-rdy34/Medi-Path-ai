"""G3 extraction report: what the expanded dictionary changes in extraction (no LLM call).

    python -m llm.dept_eval report runs/dev50 runs/dev50-g3-k30 runs/dev50-g3-k50 \\
        --out ../docs/perf/v1.2-g3

Per run folder (e0 answers of its latest version):
- zero_symptom_rate: answers that ended with no symptom
- evidence_pass_rate: kept / (kept + dropped because the evidence was missing, not in the
  input, or only severity/duration words)
- new_id_share: kept symptoms whose id is not in the service dictionary (data/mappings)
- emergency: on emergency sentences, answers where the 12 rules fire, and sentences where rules
  OR the LLM's emergency_suspected fire in more than half of the answers (the service flow);
  over_answers: rule hits on non-emergency sentences
- same_set_all_reps: sentences whose symptom-id set is the same in every repeat
Writes extract.json and extract.md with ids and numbers only.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from llm.dept_eval import cases as cases_mod
from llm.provider import SYMPTOMS_CSV, load_symptom_dictionary
from safety import red_flags

EVIDENCE_CAUSES = ("evidence_missing", "evidence_not_in_input", "evidence_severity_only")


def _latest(folder: Path) -> tuple[dict, list[dict]]:
    runs = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    runs = runs if isinstance(runs, list) else [runs]
    rows = [
        json.loads(line)
        for line in (folder / "responses.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    rows = [r for r in rows if r.get("arm") == "e0" and r.get("status") == "ok"]
    header = next((h for h in reversed(runs) if h.get("arm") == "e0"), {})
    version = header.get("version") or (rows[-1]["version"] if rows else None)
    return header, [r for r in rows if r["version"] == version]


def _frac(n: int, d: int) -> str:
    return f"{n}/{d}"


def summarize(folder: Path, cases: list[dict], base_ids: set[str] | None = None) -> dict:
    base_ids = base_ids if base_ids is not None else set(load_symptom_dictionary(SYMPTOMS_CSV))
    header, rows = _latest(Path(folder))
    by_case = {c["id"]: c for c in cases}
    rows = [r for r in rows if r["case_id"] in by_case]
    kept = dropped = new = zero = 0
    sets: dict[str, list[frozenset]] = defaultdict(list)
    emergency_votes: dict[str, list[bool]] = defaultdict(list)
    rule_hits = rule_answers = over = non_emergency_answers = 0
    for r in rows:
        resp = r["response"]
        ids = [s["symptom_id"] for s in resp.get("symptoms", [])]
        kept += len(ids)
        new += sum(i not in base_ids for i in ids)
        zero += not ids
        dropped += sum(resp.get("dropped", {}).get(c, 0) for c in EVIDENCE_CAUSES)
        sets[r["case_id"]].append(frozenset(ids))
        obs = [
            red_flags.Observation(s["symptom_id"], s.get("severity"))
            for s in resp.get("symptoms", [])
        ]
        rule = red_flags.check(obs).is_emergency
        if by_case[r["case_id"]]["emergency"]:
            rule_answers += 1
            rule_hits += rule
            emergency_votes[r["case_id"]].append(rule or bool(resp.get("emergency_suspected")))
        else:
            non_emergency_answers += 1
            over += rule
    n = len(rows)
    emergency_cases = [c["id"] for c in cases if c["emergency"] and c["id"] in sets]
    majority = sum(
        sum(v) * 2 > len(v) for cid, v in emergency_votes.items() if cid in emergency_cases
    )
    latencies = sorted(r["latency_s"] for r in rows if r.get("latency_s") is not None)
    models = Counter(r.get("served_model") for r in rows)
    return {
        "run": Path(folder).name,
        "vocab": header.get("vocab", "service"),
        "vocab_size": header.get("vocab_size"),
        "candidate_k": header.get("candidate_k"),
        "model": header.get("model"),
        "answers": n,
        "cases": len(sets),
        "zero_symptom_rate": zero / n if n else 0.0,
        "mean_symptoms": kept / n if n else 0.0,
        "evidence_pass_rate": kept / (kept + dropped) if kept + dropped else 0.0,
        "new_id_share": new / kept if kept else 0.0,
        "fallback_answers": sum(c for m, c in models.items() if m != header.get("model")),
        "same_set_all_reps": (
            sum(len(set(v)) == 1 for v in sets.values()) / len(sets) if sets else 0.0
        ),
        "emergency": {
            "rule_hit_answers": _frac(rule_hits, rule_answers),
            "rule_or_llm_majority": _frac(majority, len(emergency_cases)),
            "over_answers": _frac(over, non_emergency_answers),
        },
        "latency_p50_s": statistics.median(latencies) if latencies else None,
        "zero_symptom_cases": sorted(cid for cid, v in sets.items() if all(not s for s in v)),
    }


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def render(summaries: list[dict]) -> str:
    head = "| 지표 | " + " | ".join(s["run"] for s in summaries) + " |"
    lines = [
        "# G3 추출 비교 (개발용 문장, ID·숫자만)",
        "",
        head,
        "|---|" + "---|" * len(summaries),
    ]

    def row(name, fn):
        lines.append(f"| {name} | " + " | ".join(fn(s) for s in summaries) + " |")

    row("사전 / 후보 k", lambda s: f"{s['vocab']} ({s['vocab_size']}) / {s['candidate_k']}")
    row("응답 수 (대체 모델)", lambda s: f"{s['answers']} ({s['fallback_answers']})")
    row("증상 0개 비율", lambda s: _pct(s["zero_symptom_rate"]))
    row("응답당 증상 수", lambda s: f"{s['mean_symptoms']:.2f}")
    row("근거 확인 통과율", lambda s: _pct(s["evidence_pass_rate"]))
    row("새 증상 ID 비율", lambda s: _pct(s["new_id_share"]))
    row("3회 같은 증상 집합", lambda s: _pct(s["same_set_all_reps"]))
    row("위급 문장: 규칙 켜짐 (응답)", lambda s: s["emergency"]["rule_hit_answers"])
    row("위급 문장: 규칙 OR LLM 다수결", lambda s: s["emergency"]["rule_or_llm_majority"])
    row("비위급 문장: 규칙 켜짐 (응답)", lambda s: s["emergency"]["over_answers"])
    row(
        "LLM 응답 시간 p50 (GMS)",
        lambda s: f"{s['latency_p50_s']:.2f}초" if s["latency_p50_s"] else "-",
    )
    lines += ["", "3회 모두 증상 0개인 문장:", ""]
    lines += [f"- {s['run']}: {', '.join(s['zero_symptom_cases']) or '없음'}" for s in summaries]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, cases: list[dict] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m llm.dept_eval report")
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--cases", type=Path, default=cases_mod.DEV_CASES)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    cases = cases if cases is not None else cases_mod.load(args.cases)
    summaries = [summarize(folder, cases) for folder in args.runs]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "extract.json").write_text(
        json.dumps(summaries, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (args.out / "extract.md").write_text(render(summaries), encoding="utf-8")
    print(render(summaries))
    return 0
