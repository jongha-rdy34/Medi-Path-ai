from django.test import override_settings

from triage import clients
from triage.http_clients import HttpLLMClient, HttpMLClient, HttpSafetyClient


@override_settings(TRIAGE_CLIENTS="http", ML_SERVICE_URL="http://ml-service:8001")
def test_http_clients_are_used_in_the_running_service():
    llm, ml, safety = clients.build()

    assert isinstance(llm, HttpLLMClient) and isinstance(ml, HttpMLClient)
    assert isinstance(safety, HttpSafetyClient) and ml.base_url == "http://ml-service:8001"


@override_settings(TRIAGE_CLIENTS="stub")
def test_stubs_are_used_in_tests():
    llm, ml, safety = clients.build()

    assert isinstance(llm, clients.StubLLMClient) and isinstance(ml, clients.StubMLClient)
    assert isinstance(safety, clients.StubSafetyClient)


def test_llm_http_timeout_outlasts_the_extraction_budget(settings):
    # ml-service may spend up to LLM_EXTRACT_BUDGET_S (25 s) on one extraction (primary +
    # fallback model). The backend must wait longer than that, or it gives up first.
    settings.TRIAGE_CLIENTS = "http"
    llm, _, _ = clients.build()

    assert llm.timeout == settings.ML_LLM_TIMEOUT_S == 35.0
    assert llm.timeout > 25.0
