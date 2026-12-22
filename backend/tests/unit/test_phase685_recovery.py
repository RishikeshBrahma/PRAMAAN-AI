import asyncio
from datetime import datetime, timedelta, timezone
import json
from uuid import NAMESPACE_URL, uuid5

import httpx
import pytest
from pydantic import SecretStr

from app.ai.providers.failures import AdapterFailure, classify
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope, Status
from app.core.config import Settings
from evaluation.future_agi.phase685_alternative_smoke import execute, prepare
from evaluation.future_agi.runner import load_cases


def test_503_cooldown_and_single_recovery_probe():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    registry = HealthRegistry(MemoryHealthStore(), clock=lambda: now, degraded_seconds=60)
    scope = Scope("freemodel", "synthetic-model", "text")
    lease, _ = registry.acquire(scope, lease_seconds=5)
    error = AdapterFailure.from_http(503, None, {})
    category, impact = classify("freemodel", error, now)
    assert error.detail == "service_unavailable" and category == "degraded"
    registry.failure(lease, impact)
    assert registry.inspect(scope).status == Status.DEGRADED
    assert registry.acquire(scope, lease_seconds=5)[0] is None
    now += timedelta(seconds=60)
    probe, reason = registry.acquire(scope, lease_seconds=5)
    assert reason == "recovery" and probe.probe_token
    assert registry.acquire(scope, lease_seconds=5)[0] is None
    registry.success(probe)
    assert registry.inspect(scope).status == Status.AVAILABLE


def configured():
    return Settings(_env_file=None, enable_paid_llm=False, groq_api_key=SecretStr("synthetic"),
                    gemini_api_key=SecretStr("synthetic"), groq_text_model="test-model",
                    gemini_text_model="test-model", groq_text_billing="free",
                    gemini_text_billing="free", provider_free_tier_allowlist="groq,gemini")


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_alternative_single_mocked_attempt(provider):
    settings = prepare(configured(), provider, True)
    case = next(c for c in load_cases() if c.case_id == "observation_extraction-01")
    source = uuid5(NAMESPACE_URL, "pramaan:synthetic:" + case.case_id)
    expected = case.expected_output
    candidate = {k: expected[k] for k in ("field_key", "value", "unit")}
    candidate.update(source_id=str(source), locator=None, uncertain=False)
    content = json.dumps({"candidates": [candidate]})
    calls = []

    def respond(request):
        calls.append(request)
        body = ({"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
                if provider == "groq" else
                {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}]})
        return httpx.Response(200, json=body)

    result = asyncio.run(execute(settings, provider, httpx.MockTransport(respond)))
    assert result["status"] == "pass" and len(calls) == 1
    assert [a["provider"] for a in result["attempts"]] == [provider]


def test_alternative_refuses_unconfirmed_or_unsafe_configuration():
    base = configured()
    with pytest.raises(ValueError):
        prepare(base, "groq", False)
    with pytest.raises(ValueError):
        prepare(base.model_copy(update={"enable_paid_llm": True}), "groq", True)
    with pytest.raises(ValueError):
        prepare(base.model_copy(update={"groq_text_billing": "unknown"}), "groq", True)
    with pytest.raises(ValueError):
        prepare(base.model_copy(update={"groq_api_key": None}), "groq", True)
    with pytest.raises(ValueError):
        prepare(base.model_copy(update={"provider_free_tier_allowlist": "gemini"}), "groq", True)


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_alternative_503_is_sanitized_and_not_retried(provider):
    calls = []

    def respond(request):
        calls.append(1)
        return httpx.Response(503, json={"error": {"message": "private sentinel"}})

    result = asyncio.run(execute(prepare(configured(), provider, True), provider,
                                 httpx.MockTransport(respond)))
    assert len(calls) == 1 and result["status"] == "blocked"
    assert result["attempts"][0]["failure_detail"] == "service_unavailable"
    assert result["attempts"][0]["http_status"] == 503
    assert "private sentinel" not in json.dumps(result)
