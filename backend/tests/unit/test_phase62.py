import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from uuid import uuid4

import pytest
from pydantic import BaseModel, SecretStr

from app.ai.observability import FutureAgiSink, Observability, safe_attributes
from app.ai.providers.failures import AdapterFailure, classify
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope, Status
from app.ai.providers.router import AdapterResult, ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.ai.providers.text import error_code
from app.ai.providers.text import TextAdapter
from app.core.config import Settings
from app.devtools.verify_providers import inspect_config, live_check
from app.repositories.mock import MOCK_TEMPLATE_ID, MOCK_USERS


class Output(BaseModel):
    value: int


class Fake:
    is_mock = True

    def __init__(self, error=None):
        self.error, self.calls = error, 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.error:
            raise self.error
        return AdapterResult({'value': 1})


def config(**kwargs):
    return Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory', **kwargs)


@pytest.mark.parametrize('provider,error,category,status', [
    ('groq', AdapterFailure(status=429, retry_after='20'), 'rate_limited', Status.RATE_LIMITED),
    ('openai', AdapterFailure(status=429, code='insufficient_quota'), 'quota_exhausted', Status.QUOTA_EXHAUSTED),
    ('gemini', AdapterFailure(status=401, code='API_KEY_INVALID'), 'auth_failed', Status.AUTH_FAILED),
    ('groq', AdapterFailure(status=404, code='model_not_found'), 'unsupported', Status.DISABLED),
    ('gemini', AdapterFailure(status=429, code='RESOURCE_EXHAUSTED'), 'rate_limited', Status.RATE_LIMITED),
    ('openai', AdapterFailure(status=503), 'degraded', Status.DEGRADED),
    ('groq', AdapterFailure(kind='timeout'), 'degraded', Status.DEGRADED),
    ('openai', AdapterFailure(kind='invalid_output'), 'invalid_output', None),
    ('gemini', AdapterFailure(kind='refusal'), 'refusal', None),
    ('groq', AdapterFailure(status=400, code='invalid_argument'), 'invalid_input', None),
])
def test_classification(provider, error, category, status):
    actual, impact = classify(provider, error, datetime.now(timezone.utc))
    assert actual == category
    assert (impact.status if impact else None) == status


def test_config_inspection_and_live_approval():
    settings = config(groq_api_key=SecretStr('synthetic-secret'), groq_text_model='openai/gpt-oss-20b')
    rows = inspect_config(settings)
    assert rows[0]['documented_example'] and rows[0]['key_configured']
    assert 'synthetic-secret' not in json.dumps(rows)
    with pytest.raises(ValueError):
        asyncio.run(live_check(settings, 'groq', 'openai/gpt-oss-20b', 'synthetic-length-v1', 1, True))


def test_approved_verifier_uses_one_simulated_request(monkeypatch):
    calls = []

    async def fake_execute(self, request, schema):
        calls.append(request)
        source = request.source_ids[0]
        return AdapterResult({'candidates': [{'field_key': 'length', 'value': 12, 'unit': 'm',
            'source_id': str(source), 'locator': None, 'uncertain': False}]}, (source,))

    monkeypatch.setattr(TextAdapter, 'execute', fake_execute)
    settings = config(ai_mode='live', enable_live_llm=True, groq_api_key=SecretStr('synthetic-key'),
        groq_text_model='openai/gpt-oss-20b', groq_text_billing='free', provider_free_tier_allowlist='groq')
    report = asyncio.run(live_check(settings, 'groq', 'openai/gpt-oss-20b', 'synthetic-length-v1', 1, True))
    assert report['outcome'] == 'verified' and len(calls) == 1
    assert 'synthetic-key' not in json.dumps(report)


def test_fallback_skips_disabled_scope_and_does_not_retry():
    bad, good = Fake(AdapterFailure(status=404, code='model_not_found')), Fake()
    registry = HealthRegistry(MemoryHealthStore())
    router = ProviderRouter(config(), registry, (
        Registration(Scope('groq', 'openai/gpt-oss-20b', 'text'), bad, billing='free'),
        Registration(Scope('gemini', 'synthetic-model', 'text'), good, billing='free')))
    request = RouteRequest(uuid4(), 'text', 'synthetic-private', consent=True)
    first = asyncio.run(router.route(request, Output))
    second = asyncio.run(router.route(request, Output))
    assert first.attempts == 2 and second.attempts == 1 and (bad.calls, good.calls) == (1, 2)
    assert registry.peek(Scope('groq', 'openai/gpt-oss-20b', 'text')).status == Status.DISABLED
    reports = router.diagnostics().recent
    assert reports[0].trace_id == second.trace_id and reports[0].skipped[0].reason == 'disabled'
    assert 'synthetic-private' not in str(router.diagnostics().model_dump())


def test_disabled_and_failing_observability_do_not_break_work(monkeypatch):
    def forbidden(*args):
        raise AssertionError('SDK should not initialize')
    monkeypatch.setattr(FutureAgiSink, 'create', forbidden)
    assert Observability.from_settings(config()).status == 'disabled'
    assert Observability.from_settings(config(enable_future_agi=True)).status == 'unavailable'

    class Broken:
        def span(self, *args):
            raise RuntimeError('synthetic-private')

        def close(self):
            raise RuntimeError('synthetic-private')

    obs = Observability(Broken(), 'configured')
    router = ProviderRouter(config(), HealthRegistry(MemoryHealthStore()), (
        Registration(Scope('groq', 'synthetic-model', 'text'), Fake(), billing='free'),), obs)
    assert asyncio.run(router.route(RouteRequest(uuid4(), 'text', None, consent=True), Output)).value.value == 1
    obs.close()


def test_attribute_redaction():
    safe = safe_attributes({'prompt': 'synthetic-private', 'provider': 'synthetic-private',
        'reason': 'person@example.test', 'model_fingerprint': 'sk-synthetic-secret',
        'trace_id': 'synthetic-private', 'input_tokens': 10, 'outcome': 'success'})
    assert safe == {'input_tokens': 10, 'outcome': 'success'}


def test_google_error_info_overrides_generic_status():
    code = error_code({'code': 400, 'status': 'INVALID_ARGUMENT', 'details': [{
        '@type': 'type.googleapis.com/google.rpc.ErrorInfo', 'reason': 'API_KEY_INVALID',
        'metadata': {'private': 'synthetic-private'}}]})
    category, impact = classify('gemini', AdapterFailure(status=400, code=code), datetime.now(timezone.utc))
    assert category == 'auth_failed' and impact and impact.status == Status.AUTH_FAILED


def test_diagnostics_admin_only(client, headers):
    path = '/api/v1/provider-diagnostics'
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers('worker')).status_code == 403
    response = client.get(path, headers=headers('admin'))
    assert response.status_code == 200
    body = response.json()
    assert body['future_agi'] == 'disabled' and body['recent'] == []
    assert {p['provider'] for p in body['providers']} == {'groq', 'gemini', 'openai'}
    assert all(p['status'] == 'unconfigured' for p in body['providers'])


def test_failed_extraction_preserves_evidence(client, headers):
    base = '/api/v1'
    order = client.post(base + '/work-orders', headers=headers('supervisor', 'create'),
        json={'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    client.post(f"{base}/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
                json={'worker_id': str(MOCK_USERS['worker'])})
    session = client.post(f"{base}/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
    path = f"{base}/sessions/{session['id']}"
    evidence = client.post(path + '/text', headers=headers('worker', 'evidence'), json={'text': 'Synthetic'}).json()
    router = ProviderRouter(config(), HealthRegistry(MemoryHealthStore()), (
        Registration(Scope('groq', 'synthetic-model', 'text'), Fake(AdapterFailure(status=503)), billing='free'),))
    with pytest.raises(ProviderUnavailable):
        asyncio.run(router.route(RouteRequest(uuid4(), 'text', None, consent=True), Output))
    assert client.get(path, headers=headers('worker')).json()['revision'] == session['revision'] + 1
    assert client.get(path + '/evidence/' + evidence['id'], headers=headers('worker')).status_code == 200
    assert client.get(path + '/observations', headers=headers('worker')).json() == []


def test_optional_future_agi_sdk_with_local_exporter(monkeypatch):
    fi = pytest.importorskip('fi_instrumentation')
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    exporter = InMemorySpanExporter()
    register = fi.register

    def local_register(**kwargs):
        kwargs.pop('max_queue_size')
        kwargs.pop('max_export_batch_size')
        kwargs.pop('export_timeout_millis')
        kwargs['batch'] = False
        return register(**kwargs, span_exporter=exporter)

    monkeypatch.setattr(fi, 'register', local_register)
    monkeypatch.delenv('FI_BASE_URL', raising=False)
    monkeypatch.delenv('FI_TRACES_URL', raising=False)
    obs = Observability.from_settings(config(enable_future_agi=True, fi_api_key=SecretStr('synthetic-key'),
                                            fi_secret_key=SecretStr('synthetic-secret')))
    assert obs.status == 'configured'
    router = ProviderRouter(config(), HealthRegistry(MemoryHealthStore()), (
        Registration(Scope('groq', 'synthetic-model', 'text'), Fake(), billing='free'),), obs)
    asyncio.run(router.route(RouteRequest(uuid4(), 'text', 'synthetic-private', consent=True), Output))
    spans = exporter.get_finished_spans()
    assert {span.name for span in spans} == {'ai.extraction', 'ai.attempt'}
    assert 'synthetic-private' not in str([dict(span.attributes) for span in spans])
    assert 'synthetic-secret' not in str([dict(span.attributes) for span in spans])
    obs.close()
