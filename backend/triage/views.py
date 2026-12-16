"""Contract: contracts/openapi.yaml (/api/triage/...)."""

import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from triage import consult, ephemeral, mappings, ratelimit, service
from triage.errors import ApiError
from triage.masking import mask
from triage.models import ConsentedText, ConsultFeedback, TriageSession

NOT_HELPFUL_MAX = 2  # ratings 1-2: "도움이 안 됐어요" -> the consent question
CONSENT_DAYS = 30


class CreateSessionSerializer(serializers.Serializer):
    region_code = serializers.RegexField(r"^[0-9]{5}$", required=False)


class MessageSerializer(serializers.Serializer):
    text = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


class FeedbackSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    visited_department_code = serializers.CharField(required=False, allow_blank=True, max_length=2)
    opinion = serializers.CharField(
        required=False, allow_blank=True, max_length=500, trim_whitespace=True
    )

    def to_internal_value(self, data):
        if isinstance(data, dict) and not isinstance(data.get("rating"), int | type(None)):
            raise serializers.ValidationError({"rating": ["정수 1~5로 보내 주세요."]})
        return super().to_internal_value(data)

    def validate_visited_department_code(self, value):
        if value and value not in mappings.departments():
            raise serializers.ValidationError("진료과 목록에 없는 코드입니다.")
        return value


class ConsentSerializer(serializers.Serializer):
    allow = serializers.BooleanField()

    def to_internal_value(self, data):
        if isinstance(data, dict) and not isinstance(data.get("allow"), bool):
            raise serializers.ValidationError({"allow": ["true 또는 false로 보내 주세요."]})
        return super().to_internal_value(data)


def _reject_unknown_fields(data, serializer_cls):
    extra = set(data) - set(serializer_cls().fields) if isinstance(data, dict) else set()
    if extra:
        raise serializers.ValidationError({k: ["허용되지 않는 필드입니다."] for k in sorted(extra)})


def _get_session(session_id: str) -> TriageSession:
    try:
        return TriageSession.objects.get(pk=uuid.UUID(str(session_id)))
    except (ValueError, TriageSession.DoesNotExist):
        raise ApiError(
            404, "session_not_found", "세션을 찾을 수 없습니다. 새 세션을 시작하세요."
        ) from None


@api_view(["POST"])
def create_session(request):
    data = request.data or {}
    _reject_unknown_fields(data, CreateSessionSerializer)
    s = CreateSessionSerializer(data=data)
    s.is_valid(raise_exception=True)
    session = TriageSession.objects.create(region_code=s.validated_data.get("region_code", ""))
    body = {
        "session_id": str(session.id),
        "status": session.status,
        "created_at": session.created_at.isoformat(),
    }
    return Response(body, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def post_message(request, session_id):
    session = _get_session(session_id)
    _reject_unknown_fields(request.data, MessageSerializer)
    s = MessageSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    if session.status == TriageSession.Status.RESULT_READY:
        raise ApiError(
            409, "session_completed", "이 세션은 이미 결과가 확정됐습니다. 새 세션을 시작하세요."
        )
    ratelimit.check(request, session.id)  # before any LLM call
    return Response(service.handle_message(session, s.validated_data["text"]))


@api_view(["GET"])
def get_result(request, session_id):
    session = _get_session(session_id)
    if session.result is None:
        raise ApiError(409, "result_not_ready", "추가 질문에 먼저 답해 주세요.")
    return Response(session.result)


def _finished_log(session_id):
    session = _get_session(session_id)
    if session.result is None:
        raise ApiError(409, "result_not_ready", "추가 질문에 먼저 답해 주세요.")
    log = consult.log_for(session)
    if log is None:
        raise ApiError(409, "feedback_unavailable", "이 결과에는 의견을 남길 수 없습니다.")
    return session, log


@api_view(["POST"])
def post_feedback(request, session_id):
    """D: 1-5 rating, optional visited department and app opinion (masked). Sending again
    replaces the earlier answer. `ask_consent` tells the screen to show the consent question."""
    session, log = _finished_log(session_id)
    _reject_unknown_fields(request.data, FeedbackSerializer)
    s = FeedbackSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    data = s.validated_data
    ConsultFeedback.objects.update_or_create(
        consult_log=log,
        defaults={
            "rating": data["rating"],
            "visited_department_code": data.get("visited_department_code", ""),
            "opinion_masked": mask(data.get("opinion", ""))[:500],
            "hour_bucket": consult.hour_bucket(),
            "source": log.source,
        },
    )
    ask = data["rating"] <= NOT_HELPFUL_MAX and bool(ephemeral.get(session.id).get("texts"))
    return Response({"saved": True, "ask_consent": ask})


@api_view(["POST"])
def post_consent(request, session_id):
    """D: "입력하신 문장을 서비스 개선에 사용해도 될까요?" Only after a 1-2 rating.
    allow=true: the masked texts move to consented_text (deleted after 30 days).
    allow=false: they are dropped now. Either way they leave the scratch."""
    session, log = _finished_log(session_id)
    _reject_unknown_fields(request.data, ConsentSerializer)
    s = ConsentSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    fb = ConsultFeedback.objects.filter(consult_log=log).first()
    if fb is None or fb.rating > NOT_HELPFUL_MAX:
        raise ApiError(409, "consent_not_applicable", "동의 질문 대상이 아닙니다.")
    texts = ephemeral.pop_key(session.id, "texts")
    if not texts:
        raise ApiError(
            409,
            "consent_expired",
            "시간이 지나 입력 문장이 이미 지워졌습니다. 저장할 내용이 없습니다.",
        )
    if not s.validated_data["allow"]:
        return Response({"saved": False})
    now = timezone.now()
    with transaction.atomic():
        ConsentedText.objects.create(
            consult_log=log,
            text_masked=" / ".join(mask(t) for t in texts),
            hour_bucket=consult.hour_bucket(now),
            expires_at=now + timedelta(days=CONSENT_DAYS),
        )
    return Response({"saved": True})
