"""T50: department accuracy of a text classifier (KLUE-RoBERTa) vs the current service path.

Inputs:
  - our 59 lay sentences, llm/eval/cases.jsonl (truth = the disease's department in
    data/mappings/disease_department.csv; "with_alt" also accepts its alternative departments)
  - current service path, replayed from a saved Gemini extraction run (llm/eval/results/*.json):
    extracted symptom ids -> default dropout model Top-10 -> department with the largest summed
    probability (same rule as backend/triage/service.py department_scores). A failed extraction
    counts as wrong.
  - the text model, given as a folder saved with `save_pretrained` whose config id2label holds
    HIRA codes (notebooks/aihub_02_train_bert_department.ipynb writes it).

Also prints the 4 demo sentences, CPU latency p50/p95 (one sentence at a time) and model size.
Emergency handling is rule-based and outside this comparison: the chest-pain demo expects
응급의학과(24), which a department classifier cannot output unless trained on it.

transformers/torch are imported only when a model folder is given; they are not ml-service
dependencies (run this in Colab, or pip install them locally):

    cd ml-service
    # once, where the dropout model file exists (already committed: docs/perf/t50-service-baseline.json)
    python -m triage.bert_eval baseline
    # with a trained text model (Colab)
    python -m triage.bert_eval text /content/drive/MyDrive/medipath_aihub/t50/model --out t50_eval.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections.abc import Callable
from pathlib import Path

from triage.train import DEFAULT_VERSION, MODELS_DIR, REPO

CASES = Path(__file__).resolve().parents[1] / "llm/eval/cases.jsonl"
GOLD_CSV = REPO / "data/mappings/disease_department.csv"
DEFAULT_RESULTS = (
    Path(__file__).resolve().parents[1] / "llm/eval/results/gemini-3.5-flash-lite.json"
)
DEFAULT_BASELINE = REPO / "docs/perf/t50-service-baseline.json"
SERVICE_TOP_K = 10  # backend ML_TOP_K

# Demo sentences (docs/perf/demo-stability.md, 2026-12-08 selection) and the department shown.
DEMO = [
    {"id": "knee-2", "text": "무릎이랑 고관절이 쑤시고 걸을 때 더 아파요", "expected": "05"},
    {
        "id": "uti-2",
        "text": "소변을 봐도 시원하지 않고 소변 냄새가 심하고 아랫배 방광 쪽이 불편해요",
        "expected": "15",
    },
    {
        "id": "acne-2",
        "text": "얼굴에 블랙헤드가 많고 고름 찬 여드름이 올라오고 흉터가 남아요",
        "expected": "14",
    },
    {"id": "chest", "text": "갑자기 가슴이 아프고 식은땀이 나요", "expected": "24"},
]

Gold = dict[str, tuple[str, tuple[str, ...]]]


def load_gold(path: Path = GOLD_CSV) -> Gold:
    with path.open(encoding="utf-8") as f:
        return {
            r["disease_id"]: (
                r["department_code"],
                tuple(c for c in (r["alt_department_codes"] or "").split("|") if c),
            )
            for r in csv.DictReader(f)
        }


def service_department(ranked: list[tuple[str, float]], gold: Gold) -> str | None:
    scores: dict[str, float] = {}
    for disease, p in ranked:
        if disease in gold:
            code = gold[disease][0]
            scores[code] = scores.get(code, 0.0) + p
    return max(scores, key=scores.get) if scores else None


def accuracy(rows: list[tuple[str | None, str]], gold: Gold) -> dict:
    """rows: (predicted code or None, true disease_id)."""
    n = len(rows)
    strict = sum(pred == gold[d][0] for pred, d in rows)
    with_alt = sum(
        pred is not None and (pred == gold[d][0] or pred in gold[d][1]) for pred, d in rows
    )
    return {"n": n, "strict": round(strict / n, 3), "with_alt": round(with_alt / n, 3)}


def nearest_rank(values: list[float], q: float):
    ordered = sorted(values)
    return ordered[max(1, math.ceil(q / 100 * len(ordered))) - 1]


def timed(predict: Callable[[str], str], text: str) -> tuple[str, float]:
    start = time.perf_counter()
    code = predict(text)
    return code, time.perf_counter() - start


def service_baseline(
    cases: list[dict],
    gold: Gold,
    ranker: Callable[[list[str]], list[tuple[str, float]]],
    results: Path,
) -> dict[str, str | None]:
    """Current service path per case: saved extraction -> ranker -> summed department."""
    run = {c["id"]: c for c in json.loads(results.read_text(encoding="utf-8"))["cases"]}
    out = {}
    for case in cases:
        ids = [s["symptom_id"] for s in run[case["id"]]["extraction"]["symptoms"]]
        out[case["id"]] = service_department(ranker(ids), gold) if ids else None
    return out


def evaluate(
    cases: list[dict], gold: Gold, predict: Callable[[str], str], service: dict[str, str | None]
) -> dict:
    rows, latencies = [], []
    for case in cases:
        bert, seconds = timed(predict, case["text"])
        latencies.append(seconds * 1000)
        rows.append(
            {
                "id": case["id"],
                "disease_id": case["disease_id"],
                "truth": gold[case["disease_id"]][0],
                "bert": bert,
                "service": service[case["id"]],
            }
        )
    return {
        "bert": accuracy([(r["bert"], r["disease_id"]) for r in rows], gold),
        "service": accuracy([(r["service"], r["disease_id"]) for r in rows], gold),
        "latency_ms": {
            "p50": round(nearest_rank(latencies, 50), 1),
            "p95": round(nearest_rank(latencies, 95), 1),
        },
        "cases": rows,
    }


def load_text_model(model_dir: Path, threads: int = 1) -> Callable[[str], str]:  # pragma: no cover
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_num_threads(threads)
    tokenizer = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir).eval()

    def predict(text: str) -> str:
        enc = tokenizer(text, truncation=True, max_length=256, return_tensors="pt")
        with torch.no_grad():
            logits = model(**enc).logits[0]
        return str(model.config.id2label[int(logits.argmax())])

    return predict


def folder_mb(path: Path) -> float:
    return round(sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6, 1)


def load_cases(path: Path = CASES) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> int:  # pragma: no cover
    ap = argparse.ArgumentParser(description="T50 department accuracy: text model vs service path")
    sub = ap.add_subparsers(dest="cmd", required=True)
    base = sub.add_parser("baseline", help="service path per case (needs the dropout model file)")
    base.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    base.add_argument("--out", type=Path, default=DEFAULT_BASELINE)
    text = sub.add_parser("text", help="evaluate a saved text model against the baseline")
    text.add_argument("model_dir", type=Path)
    text.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    text.add_argument("--threads", type=int, default=1)
    text.add_argument("--out", type=Path)
    args = ap.parse_args()

    gold, cases = load_gold(), load_cases()
    if args.cmd == "baseline":
        from triage.model import TriageModel

        dropout = TriageModel.load(MODELS_DIR / f"{DEFAULT_VERSION}.joblib")
        service = service_baseline(
            cases, gold, lambda ids: dropout.predict(ids, SERVICE_TOP_K)[0], args.results
        )
        report = {
            "service_model": dropout.version,
            "results_file": args.results.name,
            "top_k": SERVICE_TOP_K,
            "accuracy": accuracy([(service[c["id"]], c["disease_id"]) for c in cases], gold),
            "cases": service,
        }
    else:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        predict = load_text_model(args.model_dir, args.threads)
        predict(cases[0]["text"])  # warm-up, not timed
        report = evaluate(cases, gold, predict, baseline["cases"])
        report["demo"] = [d | {"bert": predict(d["text"])} for d in DEMO]
        report["model_mb"] = folder_mb(args.model_dir)
        report["threads"] = args.threads
        report["service_model"] = baseline["service_model"]
        report["results_file"] = baseline["results_file"]
    out = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(out + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
