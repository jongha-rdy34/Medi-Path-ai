"""Offline evaluation of MIN_DISPLAY_PROB (mirrors backend: drop low, negligible items, keep #1)."""

from triage.display_floor_eval import displayed


def test_drops_negligible_low_items_but_keeps_the_first():
    shown = [("osteoarthritis", 0.97), ("arthritis", 0.012), ("migraine", 0.004)]

    assert displayed(shown, floor=0.01, medium=0.2) == shown[:2]
    assert displayed(shown, floor=0.02, medium=0.2) == shown[:1]


def test_the_first_item_always_stays_even_if_tiny():
    assert displayed([("acne", 0.003)], floor=0.05, medium=0.2) == [("acne", 0.003)]


def test_medium_or_high_items_are_never_dropped():
    shown = [("a", 0.5), ("b", 0.21), ("c", 0.2)]

    assert displayed(shown, floor=0.3, medium=0.2) == shown
