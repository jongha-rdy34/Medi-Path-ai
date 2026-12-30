"""Caution-tier lookup for the backend (user decisions 2026-12-24).

    python data/v12/build_caution.py      # writes data/mappings/caution.csv

Rows come from disease_department_reviewed.csv (caution=Y). Each row is written under the v1.2
disease id (snake_case name, the v12 model's class) and, for diseases the current model (v1.1,
41 diseases) also has, under its v1.1 id (V11_ALIASES). Korean texts are built here:
- reason_ko: why this needs a quick visit (from caution_reason)
- advice_ko: when to call 119 at once (from caution_condition), shown under the reason
- caution_level: urgent or soon. The backend shows the urgent text (common.caution_urgent) when
  any urgent disease is on, else the soon text (common.caution); reason_ko ends to match
- name_ko: the v1.2 name, or for a v1.1 alias row the v1.1 screen name
- condition_symptoms: if set, the caution only turns on when one of these symptoms is present
"""

from __future__ import annotations

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEWED = HERE / "disease_department_reviewed.csv"
OUT = HERE.parent / "mappings" / "caution.csv"
FIELDS = ("disease_id", "name_ko", "caution_level", "reason_ko", "advice_ko", "condition_symptoms", "guidance",
          "name_notice")  # fmt: skip

# v1.1 disease id -> v1.2 disease (same illness)
V11_ALIASES = {
    "allergy": "allergy",
    "heart_attack": "heart attack",
    "paralysis_brain_hemorrhage": "intracerebral hemorrhage",
}

REASON_KO = {
    "aortic rupture": "대동맥이 파열될 수 있어",
    "necrosis / peritonitis to sepsis": "장이 괴사하거나 복막염·패혈증으로 진행할 수 있어",
    "chronic renal failure": "만성 신부전으로 진행할 수 있어",
    "extreme pain": "심한 통증과 합병증이 생길 수 있어",
    "acute respiratory failure": "급성 호흡부전으로 진행할 수 있어",
    "anaphylaxis": "아나필락시스(심한 알레르기 반응)로 진행할 수 있어",
    "heart attack": "심근경색 등 심장 응급으로 이어질 수 있어",
    "burn severity": "화상 정도에 따라 응급 치료가 필요할 수 있어",
    "brain damage": "뇌 손상으로 이어질 수 있어",
    "seizure": "발작이 길어지거나 반복되면 위험할 수 있어",
    "brain infarction": "뇌경색으로 이어질 수 있어",
    "necrosis": "조직 괴사로 진행할 수 있어",
    "respiratory failure": "호흡부전으로 진행할 수 있어",
    "tension pneumothorax": "긴장성 기흉으로 진행할 수 있어",
    "shock and multi-organ failure": "쇼크와 여러 장기 손상으로 진행할 수 있어",
    "acute coma": "의식 저하로 이어질 수 있어",
    "malignancy": "정확한 확인을 위해 검사가 필요할 수 있어",
    # added with the 12 caution diseases (user, 2026-12-24)
    "increased intracranial pressure": "뇌압이 올라갈 수 있어",
    "sepsis / brain damage": "패혈증이나 뇌 손상으로 진행할 수 있어",
    "coma": "의식을 잃을 수 있어",
    "hypovolemic shock": "출혈로 쇼크가 올 수 있어",
    "perforation / peritonitis": "터지거나 복막염으로 진행할 수 있어",
    "rupture / hemorrhagic shock": "파열되어 출혈성 쇼크가 올 수 있어",
    "ovarian necrosis": "난소가 괴사할 수 있어",
    "testicular necrosis": "고환이 괴사할 수 있어",
    "eclampsia (seizure)": "자간증(경련)으로 진행할 수 있어",
    "permanent vision loss": "시력을 영구히 잃을 수 있어",
    "sudden death": "생명이 위험할 수 있어",
}

# A disease whose own name is the reason ("heart attack") gets its own sentence.
REASON_BY_DISEASE = {
    # review 2026-12-30
    "heart attack": "시간이 지날수록 심장 근육이 손상될 수 있어",
    "intracerebral hemorrhage": "뇌압이 올라가거나 뇌가 손상될 수 있어",
    "thoracic aortic aneurysm": "대동맥이 찢어지거나 파열될 수 있어",
}

# reason_ko ending by caution_level (review 2026-12-30)
ENDING = {"urgent": "지금 바로 확인이 필요합니다.", "soon": "빠른 진료가 필요합니다."}
V11_NAMES_CSV = HERE.parent / "mappings" / "disease_department.csv"


def v11_names() -> dict[str, str]:
    """v1.1 disease id -> the name the screen shows (alias rows use it, review 2026-12-30)."""
    with V11_NAMES_CSV.open(encoding="utf-8", newline="") as f:
        return {r["disease_id"]: r["disease_name_ko"] for r in csv.DictReader(f)}


ADVICE_KO = {
    "allergy": "목이 붓거나 숨쉬기 힘들면 바로 119에 연락하세요.",
    "angina": (
        "가슴 통증이 15분 이상 계속되거나, 가만히 있어도 계속되거나, 식은땀·호흡곤란이 함께 있거나, "
        "평소 드시는 니트로글리세린(NTG)을 드셔도 나아지지 않으면 바로 119에 연락하세요."
    ),
    "hemiplegia": "한쪽 팔다리에 힘이 빠지거나 말이 어눌해지면 바로 119에 연락하세요.",
    "burn": "물집이 생기는 등 2도 이상으로 보이면 응급실로 가세요.",
}


def slug(name: str) -> str:
    """Same as ml-service triage.data.symptom_id_from_column (the v12 model's disease ids)."""
    import re

    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", name.strip().lower())).strip("_")


def topic(name_ko: str) -> str:
    """name + 은/는 by the last syllable's final consonant."""
    last = name_ko.rstrip(")")[-1]
    code = ord(last) - 0xAC00
    has_final = 0 <= code <= 11171 and code % 28 != 0
    return f"{name_ko}{'은' if has_final else '는'}"


def rows(reviewed: list[dict]) -> list[dict]:
    caution = {r["disease"]: r for r in reviewed if r["caution"] == "Y"}
    missing = set(V11_ALIASES.values()) - set(caution)
    if missing:
        raise SystemExit(f"alias target not caution: {', '.join(sorted(missing))}")
    out = []

    names = v11_names()

    def row(disease_id: str, r: dict, name_ko: str | None = None) -> dict:
        reason = REASON_BY_DISEASE.get(r["disease"]) or REASON_KO.get(r["caution_reason"])
        if reason is None:
            raise SystemExit(f"{r['disease']}: no Korean text for reason {r['caution_reason']!r}")
        name_ko = name_ko or r["name_ko"]
        return {
            "disease_id": disease_id,
            "name_ko": name_ko,
            "caution_level": r["caution_level"],
            "reason_ko": f"{topic(name_ko)} {reason} {ENDING[r['caution_level']]}",
            "advice_ko": ADVICE_KO.get(r["disease"], ""),
            "condition_symptoms": r["condition_symptoms"],
            "guidance": r["guidance"],
            "name_notice": r["name_notice"],
        }

    for disease, r in sorted(caution.items()):
        out.append(row(slug(disease), r))
    for v11, disease in sorted(V11_ALIASES.items()):
        if v11 not in {o["disease_id"] for o in out}:
            out.append(row(v11, caution[disease], names[v11]))
    return out


def main() -> int:
    with REVIEWED.open(encoding="utf-8", newline="") as f:
        out = rows(list(csv.DictReader(f)))
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"wrote {OUT.name}: {len(out)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
