"""T54/D management commands: retention purge and the demo simulator (source=simulated)."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.utils import timezone

from triage.models import ConsentedText, ConsultFeedback, ConsultLog

pytestmark = pytest.mark.django_db


def make_log(age_days: float, **kw) -> ConsultLog:
    return ConsultLog.objects.create(
        hour_bucket=timezone.now() - timedelta(days=age_days),
        session_hash=f"{age_days}-{ConsultLog.objects.count()}".ljust(64, "x"),
        department_code="01",
        **kw,
    )


def test_purge_removes_logs_older_than_180_days_and_expired_texts():
    old, recent = make_log(181), make_log(10)
    ConsultFeedback.objects.create(consult_log=old, rating=4, hour_bucket=old.hour_bucket)
    now = timezone.now()
    expired = ConsentedText.objects.create(
        consult_log=recent, text_masked="a", hour_bucket=now, expires_at=now - timedelta(seconds=1)
    )
    kept = ConsentedText.objects.create(
        consult_log=recent, text_masked="b", hour_bucket=now, expires_at=now + timedelta(days=29)
    )

    call_command("purge_consult_data")

    assert list(ConsultLog.objects.all()) == [recent]
    assert ConsultFeedback.objects.count() == 0
    assert list(ConsentedText.objects.all()) == [kept]
    assert not ConsentedText.objects.filter(pk=expired.pk).exists()


def test_simulator_writes_a_few_days_of_marked_rows():
    call_command("simulate_consults", days=3, per_day=20, seed=7)

    logs = ConsultLog.objects.all()
    assert logs.count() == 60
    assert set(logs.values_list("source", flat=True)) == {"simulated"}
    kst = ZoneInfo("Asia/Seoul")  # the daily batch works in KST days
    days = {log.hour_bucket.astimezone(kst).date() for log in logs}
    assert len(days) == 3 and max(days) < timezone.now().astimezone(kst).date()
    assert ConsultFeedback.objects.filter(source="simulated").count() > 0
    assert all(1 <= f.rating <= 5 for f in ConsultFeedback.objects.all())
    # personal details in the fake opinions are masked like real ones
    assert not any("010-" in f.opinion_masked for f in ConsultFeedback.objects.all())
    assert ConsentedText.objects.count() > 0
    for log in logs:
        assert log.symptoms and all("symptom_id" in s for s in log.symptoms)
        assert all(len(s.get("evidence", "")) <= 30 for s in log.symptoms)


def test_simulator_can_be_cleared():
    call_command("simulate_consults", days=1, per_day=5, seed=1)
    make_log(1)

    call_command("simulate_consults", clear=True, days=0)

    assert set(ConsultLog.objects.values_list("source", flat=True)) == {"live"}
