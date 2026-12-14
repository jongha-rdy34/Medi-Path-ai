"""T54 consult log: one row per result, written by Django (no Kafka, team decision 2026-12-11)."""

from __future__ import annotations

import hashlib
import hmac
import logging

from django.conf import settings
from django.utils import timezone

from triage import ephemeral
from triage.masking import mask
from triage.models import ConsultLog, TriageSession

log = logging.getLogger("triage")
EVIDENCE_MAX = 30


def session_hash(session_id) -> str:
    key = settings.CONSULT_HASH_KEY.encode()
    return hmac.new(key, str(session_id).encode(), hashlib.sha256).hexdigest()


def hour_bucket(now=None):
    return (now or timezone.now()).replace(minute=0, second=0, microsecond=0)


def clean_evidence(evidence: dict) -> dict:
    """symptom_id -> masked span, at most 30 characters (2026-12-11 privacy rules)."""
    return {sid: mask(text)[:EVIDENCE_MAX] for sid, text in (evidence or {}).items() if text}


def remember_evidence(session_id, evidence: dict) -> None:
    """Keep the first evidence per symptom across turns, masked, in the scratch store."""
    if not evidence:
        return
    known = ephemeral.get(session_id).get("evidence", {})
    ephemeral.update(session_id, evidence=clean_evidence(evidence) | known)


def remember_text(session_id, text: str) -> None:
    """Masked turn text, kept only in the scratch until the consent answer (D)."""
    texts = ephemeral.get(session_id).get("texts", [])
    ephemeral.update(session_id, texts=[*texts, mask(text)])


def log_for(session: TriageSession) -> ConsultLog | None:
    return ConsultLog.objects.filter(session_hash=session_hash(session.id)).first()


def record(session: TriageSession, *, llm_model: str, response_ms: int) -> None:
    """Write the consult log for a finished session. Never raises: logging must not break the
    answer. Only the cause is logged."""
    try:
        evidence = ephemeral.pop_key(session.id, "evidence") or {}
        result = session.result or {}
        symptoms = [
            s | ({"evidence": evidence[s["symptom_id"]]} if s["symptom_id"] in evidence else {})
            for s in session.symptoms
        ]
        departments = result.get("recommended_departments") or [{}]
        ConsultLog.objects.create(
            hour_bucket=hour_bucket(),
            session_hash=session_hash(session.id),
            symptoms=symptoms,
            top3=[
                {"disease_id": p["disease_id"], "likelihood": p["likelihood"]}
                for p in result.get("predictions", [])
            ],
            department_code=departments[0].get("code", ""),
            is_emergency=session.emergency,
            llm_model=llm_model[:64],
            response_ms=max(0, int(response_ms)),
            turns=session.turns,
            region_code=session.region_code,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("consult_log_failed cause=%s", type(exc).__name__)
