"""Retention (2026-12-11, approved): consult logs and their feedback 180 days, consented raw
text 30 days (expires_at). The daily Airflow task runs the same rule (pipeline/consult)."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from triage.models import ConsentedText, ConsultLog

LOG_RETENTION_DAYS = 180


class Command(BaseCommand):
    help = "Delete consult logs older than 180 days and consented texts past expires_at."

    def handle(self, *args, **options):
        now = timezone.now()
        texts, _ = ConsentedText.objects.filter(expires_at__lte=now).delete()
        logs, _ = ConsultLog.objects.filter(
            hour_bucket__lt=now - timedelta(days=LOG_RETENTION_DAYS)
        ).delete()  # feedback and texts go with them (CASCADE)
        self.stdout.write(f"deleted consented_text={texts} consult_log(+related)={logs}")
