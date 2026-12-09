"""T50 fallback: Kaggle symptom combinations -> template Korean sentences -> department.

Used only if the AI Hub data cannot be prepared. Each Kaggle row gives `per_row` sentences, each
with 2-4 of its symptoms (Korean name or a synonym from data/mappings/symptoms.csv) put into a
particle-free template. Output has the same schema as build_symptom_texts.py, so the same
notebook training cells and group_split work. Template text is far more regular than real
patient wording; report results from it as an upper bound, not as expected service accuracy.

    python data/aihub/build_template_texts.py --out /content/drive/MyDrive/medipath_aihub/t50_template
(needs data/raw/kaggle_disease_prediction: python data/scripts/download.py)
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

TEMPLATES = (
    "{} 증상이 있어요",
    "요즘 {} 때문에 힘들어요",
    "며칠 전부터 {} 있어요",
    "{} 이런 증상이 계속돼요",
    "병원에 가야 할까요? {}",
    "증상: {}",
)


def render(symptom_ids: list[str], names: dict[str, list[str]], rng: random.Random) -> str:
    words = [rng.choice(names[s]) for s in symptom_ids]
    return rng.choice(TEMPLATES).format(", ".join(words))


def build_examples(
    rows: list[tuple[frozenset[str], str]],
    departments: dict[str, str],
    names: dict[str, list[str]],
    seed: int = 42,
    per_row: int = 2,
) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for symptoms, disease in rows:
        if disease not in departments:
            continue
        known = sorted(s for s in symptoms if s in names)
        if not known:
            continue
        for _ in range(per_row):
            k = rng.randint(min(2, len(known)), min(4, len(known)))
            picked = rng.sample(known, k)
            out.append(
                {
                    "text": render(picked, names, rng),
                    "label": departments[disease],
                    "labels": [departments[disease]],
                    "disease": disease,
                }
            )
    return out


def load_names(path: Path = REPO / "data/mappings/symptoms.csv") -> dict[str, list[str]]:
    with path.open(encoding="utf-8") as f:
        return {
            r["symptom_id"]: [r["name_ko"], *[s for s in (r["synonyms_ko"] or "").split("|") if s]]
            for r in csv.DictReader(f)
        }


def main() -> int:  # pragma: no cover
    sys.path.insert(0, str(REPO / "ml-service"))
    from build_symptom_texts import group_split
    from triage.data import dedupe, load_label_map, load_one_hot_csv

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True, help="Drive folder (not the repository)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--per-row", type=int, default=2)
    args = ap.parse_args()
    mapping = REPO / "data/mappings/disease_department.csv"
    with mapping.open(encoding="utf-8") as f:
        departments = {r["disease_id"]: r["department_code"] for r in csv.DictReader(f)}
    rows = dedupe(
        load_one_hot_csv(
            REPO / "data/raw/kaggle_disease_prediction/Training.csv", load_label_map(mapping)
        )
    )
    examples = build_examples(rows, departments, load_names(), args.seed, args.per_row)
    train, val, info = group_split(examples, args.seed, 0.2, 2)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, part in (("train", train), ("val", val)):
        with (args.out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            f.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in part)
    (args.out / "split_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2))
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
