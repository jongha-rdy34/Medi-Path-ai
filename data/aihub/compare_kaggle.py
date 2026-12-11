"""Compare our Kaggle disease -> department mapping with AI Hub department counts (2026-12-09).

Input: the count table from build_dept_table.py. For each of our 41 diseases (data/mappings/
disease_department.csv) it finds the AI Hub disease by English name, an alias list (Kaggle labels
have typos and abbreviations) or the Korean name, converts AI Hub subspecialties to HIRA codes
(data/mappings/aihub_department_to_hira.csv) and reports the most frequent code and its share.

Outputs (out folder, gitignored except what a person copies on purpose):
  aihub_mapping_check.csv / .md : 41-disease comparison (aggregates only, can go to docs/perf/)
  gpt_crosscheck_table.md      : only disagreements, unmatched or uncertain rows, for GPT
  unmapped_aihub_departments.csv : AI Hub department names with no HIRA code yet

    python data/aihub/compare_kaggle.py data/aihub/out/aihub_disease_department_counts.csv
"""

from __future__ import annotations

import argparse
import csv
import difflib
import re
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1]
MAPPINGS = DATA / "mappings"
DEFAULT_OUT = Path(__file__).resolve().parent / "out"
UNCERTAIN_SHARE = 0.6  # below this the AI Hub majority is not clear
SMALL_SAMPLE = 20  # fewer answers than this: weak evidence (2026-12-10)

# Extra names to look up for Kaggle labels that are abbreviated, misspelled or differently named.
# Our own guesses (no AI Hub text): the candidates column shows near matches when none of these hit.
ALIASES: dict[str, list[str]] = {
    "gerd": ["gastroesophageal reflux disease", "위식도역류질환", "역류성 식도염"],
    "peptic_ulcer": ["peptic ulcer disease", "peptic ulcer", "소화성 궤양", "위궤양"],
    "aids": ["acquired immunodeficiency syndrome", "hiv infection", "후천면역결핍증", "에이즈"],
    "drug_reaction": ["adverse drug reaction", "drug eruption", "약물 이상반응", "약진"],
    "paralysis_brain_hemorrhage": ["cerebral hemorrhage", "intracerebral hemorrhage", "뇌출혈"],
    "hemorrhoids": ["hemorrhoids", "haemorrhoids", "치핵", "치질", "piles"],
    "heart_attack": [
        "myocardial infarction",
        "acute myocardial infarction",
        "심근경색증",
        "심근경색",
    ],
    "osteoarthritis": ["osteoarthritis", "골관절염", "퇴행성 관절염"],
    "arthritis": ["rheumatoid arthritis", "관절염", "류마티스 관절염"],
    "bppv": ["benign paroxysmal positional vertigo", "양성 돌발성 두위 현훈", "이석증"],
    "common_cold": [
        "common cold",
        "감기",
        "급성 비인두염",
        "비인두염",
        "acute nasopharyngitis",
        "상기도 감염",
        "급성 상기도 감염",
        "upper respiratory infection",
    ],
    "chicken_pox": ["varicella", "chickenpox", "수두"],
    "dengue": ["dengue fever", "뎅기열"],
    "typhoid": ["typhoid fever", "장티푸스"],
    "fungal_infection": ["dermatophytosis", "tinea", "피부사상균증", "백선", "무좀"],
    "urinary_tract_infection": ["urinary tract infection", "요로감염", "방광염"],
    "jaundice": ["jaundice", "황달", "성인 황달"],
    "chronic_cholestasis": [
        "cholestasis",
        "담즙정체",
        "담즙 정체",
        "담즙정체성 간질환",
        "cholestatic liver disease",
    ],
    "hypoglycemia": ["hypoglycemia", "저혈당", "저혈당증"],
    "diabetes": ["diabetes mellitus", "당뇨병"],
    "bronchial_asthma": ["asthma", "천식", "기관지 천식"],
    "cervical_spondylosis": [
        "cervical spondylosis",
        "경추증",
        "경추 척추증",
        "목디스크",
        "경추 추간판 탈출증",
        "경추간판 탈출증",
        "cervical disc herniation",
    ],
    "migraine": ["migraine", "편두통"],
    "varicose_veins": ["varicose veins", "하지정맥류"],
    # 2026-12-10: the 11 diseases with no AI Hub match were most likely named differently.
    "allergy": [
        "알레르기",
        "알레르기 비염",
        "알레르기성 비염",
        "allergic rhinitis",
        "allergic disease",
    ],
    "gastroenteritis": [
        "위장염",
        "위장관염",
        "장염",
        "급성 위장관염",
        "급성 장염",
        "감염성 장염",
        "acute gastroenteritis",
        "enteritis",
    ],
    "hepatitis_a": ["A형 간염", "급성 A형 간염", "acute hepatitis a"],
    "hepatitis_d": ["D형 간염", "hepatitis delta", "델타 간염"],
    "hepatitis_e": ["E형 간염", "급성 E형 간염", "acute hepatitis e"],
    "alcoholic_hepatitis": [
        "알코올성 간염",
        "알코올성 간질환",
        "알코올성 간 질환",
        "alcoholic liver disease",
    ],
}


def norm(s: str) -> str:
    """Case- and punctuation-insensitive key; keeps Hangul."""
    return re.sub(r"[^0-9a-z가-힣]", "", (s or "").lower())


def strip_paren(s: str) -> str:
    return re.sub(r"\(.*?\)", "", s or "").strip()


HIRA_MAP = MAPPINGS / "aihub_department_to_hira.csv"


def load_hira_map(path: Path = HIRA_MAP) -> dict[str, str]:
    """AI Hub department name -> HIRA code. `kind=invalid` rows (no code) are left out, so they
    are skipped in training labels and counts."""
    with Path(path).open(encoding="utf-8", newline="") as f:
        return {
            re.sub(r"\s+", "", r["aihub_department"]): r["hira_code"]
            for r in csv.DictReader(f)
            if r["hira_code"]
        }


def load_invalid_departments(path: Path = HIRA_MAP) -> set[str]:
    """Names that are not departments or have no HIRA department (2026-12-10, kind=invalid)."""
    with Path(path).open(encoding="utf-8", newline="") as f:
        return {
            re.sub(r"\s+", "", r["aihub_department"])
            for r in csv.DictReader(f)
            if r.get("kind") == "invalid"
        }


def load_counts(path: Path):
    """{(kor, eng): Counter(department -> count)}"""
    by_disease: dict[tuple[str, str], Counter] = defaultdict(Counter)
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            by_disease[(r["disease_kor"], r["disease_eng"])][r["department"]] += int(r["count"])
    return by_disease


def compare(counts_csv: Path, hira: dict[str, str] | None = None) -> list[dict]:
    hira = hira or load_hira_map()
    names = {
        r["code"]: r["name_ko"]
        for r in csv.DictReader((MAPPINGS / "departments.csv").open(encoding="utf-8"))
    }
    invalid = load_invalid_departments()
    by_disease = load_counts(counts_csv)
    index: dict[str, tuple[str, str]] = {}
    for kor, eng in by_disease:
        # "치핵(치질)" is also found as "치핵"
        for key in (norm(kor), norm(eng), norm(strip_paren(kor)), norm(strip_paren(eng))):
            if key:
                index.setdefault(key, (kor, eng))
    choices = sorted({k for pair in by_disease for k in pair if k})

    rows = []
    with (MAPPINGS / "disease_department.csv").open(encoding="utf-8", newline="") as f:
        ours = list(csv.DictReader(f))
    for d in ours:
        keys = [
            d["kaggle_label"],
            strip_paren(d["disease_name_ko"]),
            *ALIASES.get(d["disease_id"], []),
        ]
        hit = next((index[norm(k)] for k in keys if norm(k) in index), None)
        row = {
            "disease_id": d["disease_id"],
            "kaggle_label": d["kaggle_label"],
            "disease_name_ko": d["disease_name_ko"],
            "our_code": d["department_code"],
            "our_department": names.get(d["department_code"], ""),
            "our_alt_codes": d.get("alt_department_codes", ""),
            "aihub_name": "",
            "aihub_eng": "",
            "n": "0",
            "aihub_top_code": "",
            "aihub_top_department": "",
            "aihub_top_share": "",
            "distribution": "",
            "agree": "-",
            "small_sample": "",
            "candidates": "",
        }
        if hit is None:
            close = set()
            for k in keys:
                close.update(difflib.get_close_matches(k, choices, n=3, cutoff=0.6))
            row["candidates"] = " / ".join(sorted(close)[:5])
            rows.append(row)
            continue
        codes: Counter = Counter()
        for dept, n in by_disease[hit].items():
            key = re.sub(r"\s+", "", dept)
            if key in invalid:
                continue
            codes[hira.get(key, "?")] += n
        total = sum(codes.values())
        if not total:
            rows.append(row)
            continue
        top, top_n = codes.most_common(1)[0]
        alts = set(filter(None, row["our_alt_codes"].split("|")))
        row.update(
            aihub_name=hit[0],
            aihub_eng=hit[1],
            n=str(total),
            aihub_top_code=top,
            aihub_top_department=names.get(top, "(대응 없음)"),
            aihub_top_share=f"{top_n / total:.2f}",
            distribution=", ".join(
                f"{names.get(c, c)}({c}) {n / total:.2f}" for c, n in codes.most_common()
            ),
            agree="Y" if top == row["our_code"] else ("alt" if top in alts else "N"),
            small_sample="Y" if total < SMALL_SAMPLE else "",
        )
        rows.append(row)
    return rows


def needs_review(r: dict) -> bool:
    return r["agree"] != "Y" or (
        r["aihub_top_share"] and float(r["aihub_top_share"]) < UNCERTAIN_SHARE
    )


def write_outputs(rows: list[dict], out: Path, counts_csv: Path | None = None) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "aihub_mapping_check.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    lines = [
        f"| 질환 | Kaggle 라벨 | 우리 진료과 | AI Hub 최다(비율) | AI Hub 건수 | 일치 | 표본 적음(<{SMALL_SAMPLE}) |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        top = (
            f"{r['aihub_top_department']}({r['aihub_top_code']}) {r['aihub_top_share']}"
            if r["aihub_name"]
            else "매칭 없음"
        )
        lines.append(
            f"| {r['disease_id']} | {r['kaggle_label']} | {r['our_department']}({r['our_code']}) "
            f"| {top} | {r['n']} | {r['agree']} | {'표본 적음' if r['small_sample'] else ''} |"
        )
    agree = Counter(r["agree"] for r in rows)
    summary = (
        "# AI Hub 진료과 대조 (자동 생성, 집계만)\n\n"
        f"일치 Y {agree['Y']} · 대안 진료과와 일치 alt {agree['alt']} · 불일치 N {agree['N']} · 매칭 없음 - {agree['-']} (총 {len(rows)})\n\n"
        + "\n".join(lines)
        + "\n"
    )
    (out / "aihub_mapping_check.md").write_text(summary, encoding="utf-8")

    review = [r for r in rows if needs_review(r)]
    gpt = [
        "| 질환(한글 / 영문) | 우리 진료과 | AI Hub 진료과 분포(건수 비율) | 비고 |",
        "|---|---|---|---|",
    ]
    for r in review:
        note = "AI Hub에서 질환을 찾지 못함" if not r["aihub_name"] else ""
        if r["candidates"]:
            note += f"; 비슷한 이름: {r['candidates']}"
        if r["small_sample"]:
            note += f"; 표본 적음(<{SMALL_SAMPLE}건)"
        gpt.append(
            f"| {r['aihub_name'] or strip_paren(r['disease_name_ko'])} / {r['aihub_eng'] or r['kaggle_label']} "
            f"| {r['our_department']}({r['our_code']}) | {r['distribution'] or '-'} | {note.strip('; ')} |"
        )
    (out / "gpt_crosscheck_table.md").write_text("\n".join(gpt) + "\n", encoding="utf-8")

    if counts_csv:
        hira = load_hira_map()
        invalid = load_invalid_departments()
        depts: Counter = Counter()
        with Path(counts_csv).open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                key = re.sub(r"\s+", "", r["department"])
                if key not in hira and key not in invalid:
                    depts[r["department"]] += int(r["count"])
        with (out / "unmapped_aihub_departments.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["aihub_department", "count"])
            w.writerows(depts.most_common())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("counts_csv", type=Path)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    rows = compare(args.counts_csv)
    write_outputs(rows, args.out, args.counts_csv)
    agree = Counter(r["agree"] for r in rows)
    print(
        f"Y={agree['Y']} alt={agree['alt']} N={agree['N']} unmatched={agree['-']} "
        f"review={sum(needs_review(r) for r in rows)} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
