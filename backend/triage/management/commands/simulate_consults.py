"""Fake consult events for the T54 demo (source=simulated). Never mixed up with real rows:
every row is marked, and --clear removes only simulated rows.

    python manage.py simulate_consults --days 5 --per-day 120
    python manage.py simulate_consults --clear --days 0
"""

from __future__ import annotations

import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.utils import timezone

from triage import consult, mappings
from triage.masking import mask
from triage.models import ConsentedText, ConsultFeedback, ConsultLog

KST = ZoneInfo("Asia/Seoul")
# disease -> [(symptom_id, lay phrase used as evidence)]; fictional sentences.
PROFILES: dict[str, list[tuple[str, str]]] = {
    "common_cold": [
        ("runny_nose", "콧물이 나요"),
        ("cough", "기침이 나요"),
        ("mild_fever", "열이 나요"),
        ("throat_irritation", "목이 칼칼해요"),
    ],
    "pneumonia": [
        ("high_fever", "열이 나요"),
        ("cough", "기침이 심해요"),
        ("phlegm", "누런 가래"),
        ("breathlessness", "숨이 차요"),
    ],
    "gastroenteritis": [
        ("diarrhoea", "설사를 해요"),
        ("vomiting", "토했어요"),
        ("abdominal_pain", "배가 아파요"),
    ],
    "migraine": [
        ("headache", "머리가 아파요"),
        ("nausea", "속이 메스꺼워요"),
        ("blurred_and_distorted_vision", "눈이 침침해요"),
    ],
    "osteoarthritis": [
        ("knee_pain", "무릎이 쑤셔요"),
        ("hip_joint_pain", "고관절이 아파요"),
        ("painful_walking", "걸을 때 아파요"),
    ],
    "urinary_tract_infection": [
        ("burning_micturition", "소변볼 때 따가워요"),
        ("bladder_discomfort", "아랫배가 불편해요"),
        ("foul_smell_of_urine", "소변 냄새가 심해요"),
    ],
    "acne": [
        ("pus_filled_pimples", "고름 찬 여드름"),
        ("blackheads", "블랙헤드가 많아요"),
        ("skin_rash", "얼굴에 뭐가 나요"),
    ],
    "gerd": [
        ("acidity", "신물이 올라와요"),
        ("stomach_pain", "속이 쓰려요"),
        ("nausea", "속이 메스꺼워요"),
    ],
    "fungal_infection": [("itching", "가려워요"), ("skin_rash", "발진이 생겼어요")],
    "hypertension": [
        ("headache", "뒷머리가 아파요"),
        ("dizziness", "어지러워요"),
        ("fatigue", "피곤해요"),
    ],
    "heart_attack": [
        ("chest_pain", "가슴이 아파요"),
        ("sweating", "식은땀이 나요"),
        ("breathlessness", "숨이 차요"),
    ],
}
WEIGHTS = {
    "common_cold": 6,
    "gastroenteritis": 4,
    "osteoarthritis": 4,
    "migraine": 3,
    "pneumonia": 2,
    "heart_attack": 1,
}
# Same phrase, a different id now and then: the batch's error analysis should find it.
CONFUSED = {"열이 나요": ("high_fever", "mild_fever"), "속이 메스꺼워요": ("nausea", "vomiting")}
MISSED = ["오한도 있어요", "몸살 기운이 있어요", "목이 부었어요", "잠을 못 자요"]
OPINIONS = [
    "결과가 빨리 나와서 좋았어요",
    "질문 선택지가 더 많았으면 좋겠어요",
    "병원 지도가 안 떠요",
    "글씨가 조금 작아요",
    "다시 연락받고 싶어요 010-1234-5678",  # masked before it is stored
    "진료과 설명이 이해하기 쉬웠어요",
    "로딩이 오래 걸려요",
]
REGIONS = ["11680", "11650", "11440", "26350", "41135", "11110", "47111"]
MODELS = ["gemini-3.5-flash-lite"] * 19 + ["gemini-3.1-flash-lite"]


class Command(BaseCommand):
    help = "Write fake consult events (source=simulated) for the last N days."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=5)
        parser.add_argument("--per-day", type=int, default=120)
        parser.add_argument("--seed", type=int, default=20261211)
        parser.add_argument("--clear", action="store_true", help="delete simulated rows first")

    def handle(self, *args, days, per_day, seed, clear, **options):
        if clear:
            n, _ = ConsultLog.objects.filter(source="simulated").delete()
            self.stdout.write(f"cleared simulated rows: {n}")
        rng = random.Random(seed)
        diseases = mappings.diseases()
        today = timezone.now().astimezone(KST).date()
        created = 0
        for back in range(1, days + 1):
            day = today - timedelta(days=back)
            for i in range(per_day):
                self._one(rng, diseases, day, f"sim-{seed}-{day}-{i}")
                created += 1
        self.stdout.write(f"simulated consult_log rows: {created}")

    def _one(self, rng, diseases, day, key):
        pool = [d for d in PROFILES if d in diseases]
        disease = rng.choices(pool, weights=[WEIGHTS.get(d, 1) for d in pool])[0]
        picked = rng.sample(PROFILES[disease], k=min(len(PROFILES[disease]), rng.randint(2, 3)))
        symptoms, seen = [], set()
        for sid, phrase in picked:
            if phrase in CONFUSED and rng.random() < 0.3:
                sid = rng.choice(CONFUSED[phrase])
            if sid not in seen:
                seen.add(sid)
                symptoms.append({"symptom_id": sid, "evidence": mask(phrase)[:30]})
        emergency = disease == "heart_attack"
        others = [d for d in pool if d != disease]
        top3 = [{"disease_id": disease, "likelihood": rng.choice(["high", "high", "medium"])}] + [
            {"disease_id": d, "likelihood": "low"} for d in rng.sample(others, k=2)
        ]
        at = datetime.combine(day, time(rng.randint(0, 23)), tzinfo=KST)
        log = ConsultLog.objects.create(
            hour_bucket=at,
            session_hash=consult.session_hash(key),
            symptoms=symptoms,
            top3=top3,
            department_code="24" if emergency else diseases[disease]["department_code"],
            is_emergency=emergency,
            llm_model=rng.choice(MODELS),
            response_ms=int(rng.lognormvariate(7.6, 0.35)),  # about 2 s
            turns=rng.choice([1, 1, 2]),
            region_code=rng.choice(REGIONS) if rng.random() < 0.8 else "",
            source="simulated",
        )
        if rng.random() < 0.6:
            rating = rng.choices([1, 2, 3, 4, 5], weights=[1, 2, 2, 4, 4])[0]
            ConsultFeedback.objects.create(
                consult_log=log,
                rating=rating,
                visited_department_code=log.department_code if rng.random() < 0.3 else "",
                opinion_masked=mask(rng.choice(OPINIONS))[:500] if rng.random() < 0.3 else "",
                hour_bucket=at,
                source="simulated",
            )
            if rating <= 2 and rng.random() < 0.5:
                text = " ".join(p for _, p in picked) + " " + rng.choice(MISSED)
                ConsentedText.objects.create(
                    consult_log=log,
                    text_masked=mask(text),
                    hour_bucket=at,
                    expires_at=at + timedelta(days=30),
                )
