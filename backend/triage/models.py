import uuid

from django.db import models


class TriageSession(models.Model):
    """One anonymous triage conversation.

    Storage policy (SPEC section 6): the user's raw text is never stored. Only
    structured symptoms (standard ids), a district code and the computed result.
    """

    class Status(models.TextChoices):
        COLLECTING = "collecting"
        RESULT_READY = "result_ready"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.COLLECTING)
    region_code = models.CharField(max_length=5, blank=True, default="")
    symptoms = models.JSONField(default=list)  # [{"symptom_id", "severity"?, "duration_days"?}]
    turns = models.PositiveSmallIntegerField(default=0)
    emergency = models.BooleanField(default=False)
    emergency_reasons = models.JSONField(default=list)
    result = models.JSONField(null=True, blank=True)  # TriageResult payload once ready
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ConsultLog(models.Model):
    """One row per result (T54, schema approved 2026-12-11). Feeds the daily batch (HDFS).

    Never stored here: the input text, coordinates, IP, or a hidden sensitive disease.
    `symptoms` evidence is masked (triage.masking) and at most 30 characters. `session_hash`
    is an HMAC of the session id, so a row cannot be tied back without the server key.
    Kept 180 days (purge_consult_data).
    """

    class Source(models.TextChoices):
        LIVE = "live"
        SIMULATED = "simulated"

    hour_bucket = models.DateTimeField(db_index=True)  # result time rounded down to the hour
    session_hash = models.CharField(max_length=64, unique=True)
    symptoms = models.JSONField(
        default=list
    )  # [{symptom_id, severity?, duration_days?, evidence?}]
    top3 = models.JSONField(default=list)  # on-screen [{disease_id, likelihood}]
    department_code = models.CharField(max_length=2)
    is_emergency = models.BooleanField(default=False)
    llm_model = models.CharField(max_length=64, blank=True, default="")
    response_ms = models.PositiveIntegerField(default=0)  # last turn, server side
    turns = models.PositiveSmallIntegerField(default=1)
    region_code = models.CharField(max_length=5, blank=True, default="")  # district only
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.LIVE)

    class Meta:
        db_table = "consult_log"


class ConsultFeedback(models.Model):
    """Feedback on one result (D). `rating` 1-5 ("도움이 됐나요?"): 1-2 not helpful, 4-5 helpful.
    `opinion_masked` is free text about the app, masked, at most 500 characters."""

    consult_log = models.OneToOneField(
        ConsultLog, on_delete=models.CASCADE, related_name="feedback"
    )
    rating = models.PositiveSmallIntegerField()
    visited_department_code = models.CharField(max_length=2, blank=True, default="")
    opinion_masked = models.CharField(max_length=500, blank=True, default="")
    hour_bucket = models.DateTimeField(db_index=True)
    source = models.CharField(
        max_length=16, choices=ConsultLog.Source.choices, default=ConsultLog.Source.LIVE
    )

    class Meta:
        db_table = "consult_feedback"


class ConsentedText(models.Model):
    """The session's input text, only when the user agreed (D). Masked; deleted at expires_at
    (30 days, purge_consult_data and the daily Airflow task)."""

    consult_log = models.ForeignKey(ConsultLog, on_delete=models.CASCADE, related_name="texts")
    text_masked = models.TextField()
    hour_bucket = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "consented_text"
