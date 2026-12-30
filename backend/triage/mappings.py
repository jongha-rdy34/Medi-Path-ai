"""Read-only lookups from data/mappings (data-foundation, T11)."""

import csv
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from django.conf import settings


def _path(name: str) -> Path:
    return Path(settings.MAPPINGS_DIR) / name


def _rows(name: str) -> list[dict]:
    with _path(name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@cache
def diseases() -> dict[str, dict]:
    return {r["disease_id"]: r for r in _rows("disease_department.csv")}


@cache
def sensitive_disease_ids() -> frozenset[str]:
    """Diseases hidden from what users see (sensitive_diseases.csv, user-reviewed list)."""
    return frozenset(r["disease_id"] for r in _rows("sensitive_diseases.csv"))


@cache
def departments() -> dict[str, str]:
    return {r["code"]: r["name_ko"] for r in _rows("departments.csv")}


@cache
def symptom_names() -> dict[str, str]:
    """symptom_id -> Korean name (symptoms.csv), for the result screen's evidence."""
    return {r["symptom_id"]: r["name_ko"] for r in _rows("symptoms.csv")}


@cache
def rare_diseases() -> dict[str, str]:
    """disease_id -> note key, for diseases rare in Korea (rare_in_korea.csv, user-reviewed)."""
    return {r["disease_id"]: r["note_key"] for r in _rows("rare_in_korea.csv")}


@dataclass(frozen=True)
class Requirement:
    """A disease is plausible when one of `any_of` is present, or one of `long_any_of` has
    lasted at least `min_days` (disease_requirements.csv, v1.1.0)."""

    any_of: frozenset[str]
    long_any_of: frozenset[str] = frozenset()
    min_days: int | None = None

    def met(self, symptoms: list[dict]) -> bool:
        if any(s["symptom_id"] in self.any_of for s in symptoms):
            return True
        return self.min_days is not None and any(
            s["symptom_id"] in self.long_any_of and (s.get("duration_days") or 0) >= self.min_days
            for s in symptoms
        )


def _ids(value: str) -> frozenset[str]:
    return frozenset(v for v in value.split("|") if v)


@cache
def disease_requirements() -> dict[str, Requirement]:
    return {
        r["disease_id"]: Requirement(
            _ids(r["any_of"]),
            _ids(r["long_any_of"]),
            int(r["min_days"]) if r["min_days"] else None,
        )
        for r in _rows("disease_requirements.csv")
    }


@dataclass(frozen=True)
class SymptomDepartment:
    code: str
    alternatives: tuple[str, ...]
    reason: str


@cache
def symptom_departments() -> dict[str, SymptomDepartment]:
    """주증상 -> department (symptom_department.csv, v1.1.0 clinical draft)."""
    return {
        r["symptom_id"]: SymptomDepartment(
            r["department_code"],
            tuple(c for c in r["alt_department_codes"].split("|") if c),
            r["reason_ko"],
        )
        for r in _rows("symptom_department.csv")
    }


@dataclass(frozen=True)
class CautionRow:
    level: str  # urgent (check now) or soon (see a doctor soon), user decision 2026-12-24
    reason_ko: str
    advice_ko: str
    condition_symptoms: frozenset[str]  # empty: always; else one of these must be present
    guidance: str
    name_notice: bool


@cache
def caution() -> dict[str, CautionRow]:
    """Caution tier (caution.csv, built by data/v12/build_caution.py, user decisions 2026-12-24)."""
    return {
        r["disease_id"]: CautionRow(
            level=r["caution_level"],
            reason_ko=r["reason_ko"],
            advice_ko=r["advice_ko"],
            condition_symptoms=_ids(r["condition_symptoms"]),
            guidance=r["guidance"],
            name_notice=r["name_notice"] == "Y",
        )
        for r in _rows("caution.csv")
    }


@cache
def caution_texts() -> dict:
    """Caution, name-notice and guidance texts (caution_guidance.json)."""
    return json.loads(_path("caution_guidance.json").read_text(encoding="utf-8"))
