"""Choose MIN_DISPLAY_PROB: drop on-screen items that are "low" and below this model probability.

When the first disease is near-certain, ranks 2-3 carry probabilities close to zero and the
model fills them with unrelated diseases (docs/perf/demo-stability.md). The backend drops such
items after hiding sensitive diseases and the rare-disease reorder; the first item always stays.
This reports, per candidate floor, how many items the screen shows and how often the true
disease that was in the on-screen Top-3 disappears. No API calls.

Usage (from ml-service/, needs data/raw and the default model file):
    python -m triage.display_floor_eval --out ../docs/perf/display-floor.json \
        llm/eval/results/gemini-3.5-flash-lite.json [more results files ...]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from triage.data import dedupe, group_split, load_label_map, load_one_hot_csv, make_short_set
from triage.model import TriageModel
from triage.rare_weight_eval import MAPPINGS, _ids, screen_top3
from triage.train import DEFAULT_PATHS, DEFAULT_VERSION, MODELS_DIR

FLOORS = (0.0, 0.005, 0.01, 0.02, 0.05)
RARE_WEIGHT = 0.5  # RARE_DISEASE_WEIGHT (user-confirmed)
MEDIUM = 0.2  # LIKELIHOOD_MEDIUM: below it an item is "low"


def displayed(shown: list[tuple[str, float]], floor: float, medium: float = MEDIUM):
    """Keep the first item; drop later ones that are "low" and below `floor`."""
    return shown[:1] + [(d, p) for d, p in shown[1:] if not (p < floor and p < medium)]


def evaluate(cases, floor: float) -> dict:
    counts = {1: 0, 2: 0, 3: 0}
    truth_shown = truth_in_top3 = dropped = 0
    for shown, truth in cases:
        kept = displayed(shown, floor)
        counts[len(kept)] += 1
        dropped += len(shown) - len(kept)
        if truth in {d for d, _ in shown}:
            truth_in_top3 += 1
            truth_shown += truth in {d for d, _ in kept}
    n = len(cases)
    return {
        "cases": n,
        "items_1_2_3": [round(counts[k] / n, 3) for k in (1, 2, 3)],
        "dropped_items": dropped,
        "truth_kept": f"{truth_shown}/{truth_in_top3}",
        "truth_lost": truth_in_top3 - truth_shown,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare MIN_DISPLAY_PROB values")
    parser.add_argument("results", nargs="*", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    model = TriageModel.load(MODELS_DIR / f"{DEFAULT_VERSION}.joblib")
    rare = _ids(MAPPINGS / "rare_in_korea.csv")
    hidden = _ids(MAPPINGS / "sensitive_diseases.csv")
    rows = load_one_hot_csv(
        DEFAULT_PATHS["training_csv"], load_label_map(DEFAULT_PATHS["disease_department_csv"])
    )
    _, _, test = group_split(dedupe(rows), seed=args.seed)
    sets = {"short_test": [(sorted(s), d) for s, d in make_short_set(test, seed=args.seed)]}
    for path in args.results:
        run = json.loads(path.read_text(encoding="utf-8"))
        sets[f"e2e:{path.stem}"] = [
            ([s["symptom_id"] for s in c["extraction"]["symptoms"]], c["disease_id"])
            for c in run["cases"]
            if c["extraction"]["symptoms"]
        ]
    shown = {
        name: [
            (screen_top3(model.predict(ids, top_k=10)[0], rare, hidden, RARE_WEIGHT), truth)
            for ids, truth in cases
            if truth not in hidden
        ]
        for name, cases in sets.items()
    }
    report = {"model": model.version, "rare_weight": RARE_WEIGHT, "floors": {}}
    for floor in FLOORS:
        report["floors"][str(floor)] = {name: evaluate(s, floor) for name, s in shown.items()}
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
