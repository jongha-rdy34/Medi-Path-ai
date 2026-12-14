"""T54: one consult_log row per result (2026-12-11 decision, schema approved by the user).

Stored: hour bucket, session hash, symptom ids with masked evidence, on-screen Top-3 with
labels, department, emergency flag, LLM model, response time, turns, district. Never: the
full input text, coordinates, IP, or a hidden sensitive disease.
"""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from tests.test_sensitive_diseases import REAL_TOP10, FixedML
from tests.test_triage_api import create, send
from triage import clients, ephemeral
from triage.models import ConsentedText, ConsultFeedback, ConsultLog, TriageSession

pytestmark = pytest.mark.django_db


class EvidenceLLM(clients.StubLLMClient):
    """Stub that also returns evidence, like ml-service 0.6.0, and a phone number in one."""

    def extract_symptoms(self, text):
        out = super().extract_symptoms(text)
        out.evidence = {s["symptom_id"]: f"{text[:20]} 010-1234-5678" for s in out.symptoms}
        out.model = "gemini-test"
        return out


@pytest.fixture
def llm(monkeypatch):
    stub = EvidenceLLM()
    monkeypatch.setattr(clients, "llm_client", stub)
    return stub


def test_a_result_writes_one_consult_log(client, llm):
    sid = create(client, {"region_code": "11680"}).json()["session_id"]
    text = "어제부터 열이 나고 기침과 가래가 나와요"

    assert send(client, sid, text).json()["status"] == "result_ready"

    log = ConsultLog.objects.get()
    assert log.session_hash != sid and len(log.session_hash) == 64
    assert log.hour_bucket.minute == 0 and log.hour_bucket.second == 0
    assert abs(log.hour_bucket - timezone.now()) < timedelta(hours=1)
    assert {s["symptom_id"] for s in log.symptoms} == {"high_fever", "cough", "phlegm"}
    evidence = [s["evidence"] for s in log.symptoms]
    assert all(len(e) <= 30 for e in evidence)
    assert all("010-1234" not in e for e in evidence)  # masked before it is stored
    result = TriageSession.objects.get(pk=sid).result
    assert log.top3 == [
        {"disease_id": p["disease_id"], "likelihood": p["likelihood"]}
        for p in result["predictions"]
    ]
    assert log.department_code == result["recommended_departments"][0]["code"]
    assert log.is_emergency is False and log.llm_model == "gemini-test"
    assert log.turns == 1 and log.region_code == "11680" and log.source == "live"
    assert log.response_ms >= 0


def test_evidence_from_an_earlier_turn_is_kept_until_the_result(client, llm):
    sid = create(client).json()["session_id"]
    send(client, sid, "어제부터 열이 나요")  # one symptom: follow-up questions
    assert ConsultLog.objects.count() == 0

    send(client, sid, "기침도 해요")

    log = ConsultLog.objects.get()
    by_id = {s["symptom_id"]: s.get("evidence", "") for s in log.symptoms}
    assert by_id["high_fever"].startswith("어제부터 열이 나요")
    assert by_id["cough"].startswith("기침도 해요")
    assert log.turns == 2
    assert "evidence" not in ephemeral.get(sid)  # dropped from Redis once the log is written


def test_the_log_never_holds_raw_text_coordinates_ip_or_hidden_diseases(client, llm, monkeypatch):
    monkeypatch.setattr(clients, "ml_client", FixedML(REAL_TOP10))
    sid = create(client).json()["session_id"]
    text = "열이 높고 기침과 가래가 있고 숨이 차요"

    send(client, sid, text)

    log = ConsultLog.objects.get()
    row = json.dumps(
        {f.name: str(getattr(log, f.name)) for f in ConsultLog._meta.fields}, ensure_ascii=False
    )
    assert text not in row
    assert "aids" not in row and "후천성" not in row  # hidden sensitive disease
    names = {f.name for f in ConsultLog._meta.fields}
    for model in (ConsultLog, ConsultFeedback, ConsentedText):
        names |= {f.name for f in model._meta.fields}
    assert not names & {
        "text",
        "raw_text",
        "lat",
        "lng",
        "latitude",
        "longitude",
        "ip",
        "ip_address",
    }


def test_a_failing_log_write_does_not_break_the_answer(client, llm, monkeypatch, caplog):
    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(ConsultLog.objects, "create", boom)
    sid = create(client).json()["session_id"]

    res = send(client, sid, "열이 나고 기침과 가래가 나와요")

    assert res.status_code == 200 and res.json()["status"] == "result_ready"
    assert "consult_log_failed" in caplog.text and "기침" not in caplog.text


def test_emergency_results_are_logged_too(client, llm):
    sid = create(client).json()["session_id"]

    send(client, sid, "갑자기 가슴이 아프고 숨이 차요")

    log = ConsultLog.objects.get()
    assert log.is_emergency is True and log.department_code == "24"
