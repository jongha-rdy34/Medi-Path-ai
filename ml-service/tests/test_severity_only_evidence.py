"""v1.1.1 (12/22 report): "매우 심함" was stored as the evidence of altered_sensorium,
weakness_of_one_body_side, lack_of_concentration and neck_pain. Reproduced on 12/23: a follow-up
card that names a symptom ("집중하기 어려운 정도는 어떤가요?") answered with a severity chip
("→ 매우 심함") came back as that symptom with the chip as its evidence. Evidence made only of
severity or duration words cannot show which symptom the user has, so it adds no symptom.
A "네" answer, or evidence that names the symptom, is kept. The sentences are made-up test text.
"""

import pytest

from llm.provider import is_severity_or_duration_only, sanitize_symptoms

ALLOWED = {"lack_of_concentration", "stiff_neck", "headache", "breathlessness", "altered_sensorium"}


@pytest.mark.parametrize(
    "evidence",
    [
        "매우 심함",
        "참기 힘든 극심한 통증",
        "일상생활에 지장을 주는 심한 통증",
        "조금 불편함",
        "1~2일 전",
        "일주일 이상 됨",
        "오늘 시작됨",
        "3일 이상",
        "참을 만함",
    ],
)
def test_severity_or_duration_words_alone(evidence):
    assert is_severity_or_duration_only(evidence)


@pytest.mark.parametrize(
    "evidence",
    [
        "네",
        "있어요",
        "뒷목이 뻐근한가요? → 네",
        "의식이 흐려지거나",
        "심한 두통",
        "숨이 차요",
        "3일째 기침",
    ],
)
def test_evidence_that_names_a_symptom_or_says_yes(evidence):
    assert not is_severity_or_duration_only(evidence)


def test_severity_answer_adds_no_symptom():
    text = "집중하기 어려운 정도는 어떤가요? → 매우 심함"
    items = [{"symptom_id": "lack_of_concentration", "severity": "severe", "evidence": "매우 심함"}]
    dropped = {}

    assert sanitize_symptoms(items, ALLOWED, text, dropped) == []
    assert dropped == {"evidence_severity_only": 1}


def test_yes_answer_and_named_symptom_are_kept():
    text = "뒷목이 뻐근한가요? → 네 / 의식이 흐려지거나 한쪽 몸에 힘이 빠지나요? → 매우 심함"
    items = [
        {"symptom_id": "stiff_neck", "evidence": "뒷목이 뻐근한가요? → 네"},
        {"symptom_id": "altered_sensorium", "severity": "severe", "evidence": "의식이 흐려지거나"},
    ]

    kept = sanitize_symptoms(items, ALLOWED, text)

    assert [s.symptom_id for s in kept] == ["stiff_neck", "altered_sensorium"]
