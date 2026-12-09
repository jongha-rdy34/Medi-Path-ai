"""T50 data: AI Hub '증상' answers -> (masked text, HIRA department) examples, split by disease.

  - Only answers with intention == "증상"; input text = intro + body (conclusion optional).
  - The disease name (Korean/English, spacing variants, the '증/병' suffix, names in parentheses) is
    replaced with [질환], so the model learns from the symptom description, not the name.
  - Label: the first listed department that maps to a HIRA code (aihub_department_to_hira.csv);
    answers whose departments do not map are skipped and counted.
  - Split by disease (a disease is never in both train and validation), per label, seeded. Labels
    with fewer than `min_diseases` diseases are dropped and reported.

The examples contain AI Hub text, so they are written only to the Colab/Drive path given on the
command line, never into the repository:

    python data/aihub/build_symptom_texts.py <VL.zip.part0 | .zip | folder> --out <folder outside the repo>
    # Windows PowerShell
    python data/aihub/build_symptom_texts.py "D:\\aihub\\VL.zip.part0" --out "D:\\aihub\\t50"
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from _input import AihubInputError, iter_json_docs
from build_dept_table import normalize_department

MASK = "[질환]"
SUFFIXES = ("증", "병")


def _parts(name: str) -> list[str]:
    """'치핵(치질)' -> ['치핵', '치질']"""
    return [p.strip() for p in re.split(r"[()（）]", name or "") if p.strip()]


def name_variants(kor: str, eng: str) -> list[str]:
    out: list[str] = []
    for p in _parts(kor):
        nospace = re.sub(r"\s+", "", p)
        out += [p, nospace]
        if len(nospace) > 2 and nospace.endswith(SUFFIXES):
            out.append(nospace[:-1])  # 심근경색증 -> 심근경색
    for p in _parts(eng):
        out.append(p)
    return list(dict.fromkeys(v for v in out if len(v) >= 2))


def _pattern(variant: str) -> str:
    # Spacing is free inside a name: "심근 경색" matches "심근경색"; English is case-insensitive.
    chars = [re.escape(c) for c in re.sub(r"\s+", "", variant)]
    return r"\s*".join(chars)


def mask_disease(text: str, kor: str, eng: str) -> str:
    variants = sorted(name_variants(kor, eng), key=lambda v: -len(re.sub(r"\s+", "", v)))
    for v in variants:
        text = re.sub(_pattern(v), MASK, text, flags=re.IGNORECASE)
    return text


def build_examples(source: Path, hira: dict[str, str], include_conclusion: bool = False):
    examples = []
    stats = Counter()
    for _, raw in iter_json_docs(source):
        try:
            doc = json.loads(raw.decode("utf-8-sig"))
            kor = (doc["disease_name"].get("kor") or "").strip()
            eng = (doc["disease_name"].get("eng") or "").strip()
            answer = doc.get("answer") or {}
            departments = doc.get("department") or []
            if isinstance(departments, str):
                departments = [departments]
        except (ValueError, KeyError, TypeError, AttributeError):
            stats["skipped"] += 1
            continue
        if (doc.get("intention") or "").strip() != "증상":
            stats["not_symptom"] += 1
            continue
        codes = [hira[d] for d in (normalize_department(x) for x in departments) if d in hira]
        if not codes:
            stats["unmapped_department"] += 1
            continue
        parts = [answer.get("intro"), answer.get("body")]
        if include_conclusion:
            parts.append(answer.get("conclusion"))
        text = " ".join(p.strip() for p in parts if p and p.strip())
        if not text:
            stats["empty_text"] += 1
            continue
        examples.append(
            {
                "text": mask_disease(text, kor, eng),
                "label": codes[0],
                "labels": list(dict.fromkeys(codes)),
                "disease": kor or eng,
            }
        )
        stats["kept"] += 1
    return examples, dict(stats)


def group_split(
    examples: list[dict], seed: int = 42, val_share: float = 0.2, min_diseases: int = 2
):
    by_disease: dict[str, Counter] = defaultdict(Counter)
    for e in examples:
        by_disease[e["disease"]][e["label"]] += 1
    disease_label = {d: c.most_common(1)[0][0] for d, c in by_disease.items()}
    diseases_of: dict[str, list[str]] = defaultdict(list)
    for d, lab in disease_label.items():
        diseases_of[lab].append(d)

    rng = random.Random(seed)
    val_diseases: set[str] = set()
    dropped: dict[str, dict] = {}
    kept: list[str] = []
    for lab in sorted(diseases_of):
        ds = sorted(diseases_of[lab])
        if len(ds) < min_diseases:
            dropped[lab] = {
                "diseases": len(ds),
                "examples": sum(1 for e in examples if e["label"] == lab),
            }
            continue
        kept.append(lab)
        rng.shuffle(ds)
        n_val = min(len(ds) - 1, max(1, round(len(ds) * val_share)))
        val_diseases.update(ds[:n_val])

    train = [e for e in examples if e["label"] in kept and e["disease"] not in val_diseases]
    val = [e for e in examples if e["label"] in kept and e["disease"] in val_diseases]
    info = {
        "kept_labels": kept,
        "dropped_labels": dropped,
        "train": dict(Counter(e["label"] for e in train)),
        "val": dict(Counter(e["label"] for e in val)),
        "train_diseases": len({e["disease"] for e in train}),
        "val_diseases": len({e["disease"] for e in val}),
    }
    return train, val, info


def main() -> int:
    from compare_kaggle import load_hira_map

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path, help="VL.zip.part0 (other parts found), .zip or folder")
    ap.add_argument("--out", type=Path, required=True, help="Drive folder (never the repository)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--val-share", type=float, default=0.2)
    ap.add_argument("--min-diseases", type=int, default=2)
    ap.add_argument("--with-conclusion", action="store_true")
    args = ap.parse_args()
    repo = Path(__file__).resolve().parents[2]
    if args.out.resolve().is_relative_to(repo):
        print("--out must be outside the repository (AI Hub text)", file=sys.stderr)
        return 2
    try:
        examples, stats = build_examples(args.source, load_hira_map(), args.with_conclusion)
    except AihubInputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    train, val, info = group_split(examples, args.seed, args.val_share, args.min_diseases)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("val", val)):
        with (args.out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for e in rows:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    summary = {"stats": stats, **info}
    (args.out / "split_info.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
