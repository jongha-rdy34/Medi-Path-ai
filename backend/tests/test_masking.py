"""Shared masking rule (2026-12-11 privacy rules, AGENTS.md section 4)."""

import pytest

from triage.masking import mask


@pytest.mark.parametrize(
    "text, expected",
    [
        ("연락은 010-1234-5678로 주세요", "연락은 [전화번호]로 주세요"),
        ("01012345678 이에요", "[전화번호] 이에요"),
        ("집 전화 02 345 6789", "집 전화 [전화번호]"),
        ("+82 10-1234-5678", "[전화번호]"),
        ("메일 hong.gil+dong@example.co.kr 로", "메일 [이메일] 로"),
        ("주민번호 900101-1234567", "주민번호 [주민번호]"),
        ("9001011234567 입니다", "[주민번호] 입니다"),
        ("카드 1234-5678-9012-3456", "카드 [카드번호]"),
        ("카드 1234 5678 9012 3456", "카드 [카드번호]"),
        ("서울시 강남구 테헤란로 123에 살아요", "서울시 강남구 [주소]에 살아요"),
        ("판교역로 235번길 12 근처", "[주소] 근처"),
        ("101동 1203호예요", "[주소]예요"),
        ("산 12번지", "산 [주소]"),
    ],
)
def test_personal_details_are_masked(text, expected):
    assert mask(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "어제부터 열이 38도까지 나요",
        "3일 전부터 하루에 5번 설사해요",
        "증상이 언제부터 시작됐나요? → 1~2일 전",
        "혈압이 140에 90이에요",
        "2026년 12월 11일부터 기침",
        "체중이 10kg 빠졌어요",
        "강남구에 살아요",  # district only: allowed (SPEC 6)
    ],
)
def test_symptom_text_is_left_alone(text):
    assert mask(text) == text


def test_mask_handles_empty_and_none():
    assert mask("") == "" and mask(None) == ""
