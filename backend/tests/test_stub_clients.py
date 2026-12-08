"""The AI stubs used by E2E (TRIAGE_CLIENTS=stub) follow the demo sentence (docs/demo/scenarios.md)."""

from triage.clients import StubLLMClient, StubMLClient

DEMO = "몸에 가려운 발진이 오돌토돌 올라오고 피부에 얼룩덜룩한 반점이 생겼어요"


def test_stub_extracts_the_demo_skin_symptoms():
    ids = [s["symptom_id"] for s in StubLLMClient().extract_symptoms(DEMO).symptoms]

    assert ids == ["itching", "skin_rash", "dischromic_patches"]


def test_stub_ranks_the_demo_like_the_real_model():
    _, ranked = StubMLClient().predict(["itching", "skin_rash", "dischromic_patches"], top_k=3)

    assert [d for d, _ in ranked] == ["fungal_infection", "drug_reaction", "chicken_pox"]
    assert ranked[0][1] >= 0.7  # shown as "가능성 높음"


KNEE = "무릎이랑 고관절이 쑤시고 걸을 때 더 아파요"  # main demo since 2026-12-08


def test_stub_extracts_the_knee_demo_symptoms():
    ids = [s["symptom_id"] for s in StubLLMClient().extract_symptoms(KNEE).symptoms]

    assert ids == ["knee_pain", "hip_joint_pain", "painful_walking"]


def test_stub_ranks_the_knee_demo_like_the_real_model():
    _, ranked = StubMLClient().predict(["knee_pain", "hip_joint_pain", "painful_walking"], top_k=3)

    # Near-certain first disease, near-zero runners-up (left off the screen by MIN_DISPLAY_PROB).
    assert [d for d, _ in ranked] == ["osteoarthritis", "arthritis", "migraine"]
    assert ranked[0][1] >= 0.7 and ranked[1][1] < 0.02
