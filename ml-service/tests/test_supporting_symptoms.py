"""v1.1.0 result screen (Head 12/20): each candidate disease shows which of the user's symptoms
back it up. Taken from the model itself: the given symptoms with a positive weight for that
disease, strongest first. Unknown ids and risk factors never appear."""

from fastapi.testclient import TestClient

from app.main import app
from tests.contract import validate
from tests.test_predict_api import ROWS, VOCAB
from triage.model import TriageModel

ML = "ml-service.openapi.yaml"


def model():
    return TriageModel.fit(ROWS, VOCAB, version="test-0")


def test_supporting_symptoms_are_given_symptoms_that_raise_the_disease():
    m = model()

    assert m.supporting(["high_fever", "cough", "itching"], "pneumonia") == ["cough", "high_fever"]
    assert m.supporting(["high_fever", "cough", "itching"], "fungal_infection") == ["itching"]


def test_unknown_ids_and_risk_factors_never_support():
    m = model()

    got = m.supporting(["cough", "not_a_symptom", "family_history"], "pneumonia")

    assert got == ["cough"]


def test_predict_returns_supporting_symptom_ids():
    with TestClient(app) as c:
        app.state.model = model()
        body = {"symptoms": [{"symptom_id": "high_fever"}, {"symptom_id": "cough"}]}

        data = c.post("/predict", json=body).json()

    validate(data, ML, "PredictResponse")
    first = data["predictions"][0]
    assert first["disease_id"] == "pneumonia"
    assert set(first["supporting_symptom_ids"]) == {"high_fever", "cough"}
    assert all(
        set(p["supporting_symptom_ids"]) <= {"high_fever", "cough"} for p in data["predictions"]
    )
