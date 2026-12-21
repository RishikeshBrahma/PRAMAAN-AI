import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.ai.providers.failures import AdapterFailure, classify
from app.ai.providers.freemodel import FreeModelAdapter, freemodel_registrations
from app.ai.providers.freemodel_budget import MemoryBudget, RESERVATION
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope, Status
from app.ai.providers.router import AdapterResult, ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.ai.providers.text import TextExtraction, TextInput, TextSource
from app.core.config import Settings

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
MODEL = 'deepseek-v4.1-flash-1017'


def config(**kw):
    values = dict(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
        ai_mode='live', enable_live_llm=True, enable_paid_llm=False, enable_freemodel=True,
        freemodel_account_confirmed_free=True, freemodel_api_key=SecretStr('synthetic-key'),
        freemodel_cycle_anchor=NOW, freemodel_initial_used_tokens=0,
        llm_text_order='freemodel,groq', provider_free_tier_allowlist='freemodel,groq')
    values.update(kw)
    return Settings(**values)


def request(synthetic=True):
    source = uuid4()
    return RouteRequest(uuid4(), 'text', TextInput(
        sources=(TextSource(id=source, text='Synthetic length is 12 m.'),),
        field_keys=('length',)), (source,), consent=True, synthetic=synthetic)


def response(req, model='deepseek-v4.1-flash-1017'):
    candidate = dict(field_key='length', value=12, unit='m', source_id=str(req.source_ids[0]),
                     locator=None, uncertain=False)
    return {'model': model, 'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({'candidates': [candidate]})}}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 4}}


@pytest.mark.parametrize('model', ['deepseek-v4.1-flash-1017', 'glm-5.3-flash'])
def test_extraction_and_accounting(model):
    req = request()
    budget = MemoryBudget(NOW, 0, clock=lambda: NOW)
    seen = []
    def handle(r):
        seen.append(r)
        assert str(r.url) == 'https://freemodel.in/v1/chat/completions'
        assert r.headers['authorization'] == 'Bearer synthetic-key'
        body = json.loads(r.content)
        assert body['model'] == model and body['response_format']['json_schema']['strict']
        return httpx.Response(200, json=response(req, model))
    adapter = FreeModelAdapter(config(freemodel_model=model), budget, transport=httpx.MockTransport(handle))
    result = asyncio.run(adapter.execute(req, TextExtraction))
    assert result.source_ids == req.source_ids and result.payload['candidates'][0]['value'] == 12
    assert len(seen) == 1 and sum(e.amount for e in budget.entries.values()) == 16


@pytest.mark.parametrize('bad', ['json', 'source', 'field', 'refusal'])
def test_bad_output_and_refusal(bad):
    req = request()
    body = response(req)
    message = body['choices'][0]['message']
    if bad == 'json':
        message['content'] = 'invalid'
    elif bad == 'refusal':
        message['refusal'] = 'refused'
    else:
        data = json.loads(message['content'])
        data['candidates'][0]['source_id' if bad == 'source' else 'field_key'] = 'invented'
        message['content'] = json.dumps(data)
    budget = MemoryBudget(NOW, 0, clock=lambda: NOW)
    adapter = FreeModelAdapter(config(), budget, transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    with pytest.raises(AdapterFailure) as err:
        asyncio.run(adapter.execute(req, TextExtraction))
    assert err.value.kind == ('refusal' if bad == 'refusal' else 'invalid_output')
    assert sum(e.amount for e in budget.entries.values()) == RESERVATION


@pytest.mark.parametrize('status,code,category,state', [
    (402, 'tokens_exhausted', 'quota_exhausted', Status.QUOTA_EXHAUSTED),
    (402, 'key_token_limit_reached', 'quota_exhausted', Status.QUOTA_EXHAUSTED),
    (429, 'account_rate_limit_exceeded', 'rate_limited', Status.RATE_LIMITED),
    (401, 'invalid_api_key', 'auth_failed', Status.AUTH_FAILED),
    (404, 'model_not_available', 'unsupported', Status.DISABLED),
    (403, 'upgrade_required', 'paid_restricted', Status.DISABLED),
    (402, 'plan_tokens_used', 'paid_restricted', Status.DISABLED),
    (400, 'invalid_json', 'invalid_input', None),
    (400, 'content_policy_violation', 'refusal', None),
])
def test_classification(status, code, category, state):
    actual, impact = classify('freemodel', AdapterFailure(status=status, code=code, retry_after='15'), NOW)
    assert actual == category and (impact.status if impact else None) == state
    if status == 429:
        assert impact.retry_at == NOW + timedelta(seconds=15)


def test_budget_concurrency_rate_cycle_and_reset():
    clock = [NOW]
    budget = MemoryBudget(NOW, 0, clock=lambda: clock[0])
    def reserve(_):
        try:
            return budget.reserve(MODEL)
        except AdapterFailure:
            return None
    with ThreadPoolExecutor(max_workers=12) as pool:
        leases = [x for x in pool.map(reserve, range(12)) if x]
    assert len(leases) == 3
    for lease in leases:
        budget.settle(lease, 10)
    for _ in range(27):
        budget.settle(budget.reserve('glm-5.3-flash'), 10)
    with pytest.raises(AdapterFailure) as err:
        budget.reserve(MODEL)
    assert err.value.status == 429
    clock[0] += timedelta(seconds=60)
    budget.reserve(MODEL)
    exhausted = MemoryBudget(NOW, 1_000_000, clock=lambda: clock[0])
    with pytest.raises(AdapterFailure) as err:
        exhausted.reserve(MODEL)
    assert err.value.status == 402 and err.value.quota_reset_at == NOW + timedelta(days=30)
    clock[0] += timedelta(days=30)
    exhausted.reserve(MODEL)


class Backup:
    is_mock = True
    def __init__(self):
        self.calls = 0
    async def execute(self, req, schema):
        self.calls += 1
        return AdapterResult({'candidates': []})


@pytest.mark.parametrize('status,code', [(402, 'tokens_exhausted'), (429, 'rate_limit_exceeded'),
                                         (401, 'invalid_api_key'), (400, 'content_policy_violation')])
def test_router_skips_account_and_never_bypasses_refusal(status, code):
    calls = []
    def handle(_):
        calls.append(1)
        return httpx.Response(status, json={'error': {'code': code}}, headers={'Retry-After': '20'})
    settings = config()
    budget = MemoryBudget(NOW, 0, clock=lambda: NOW)
    adapter = FreeModelAdapter(settings, budget, transport=httpx.MockTransport(handle))
    backup = Backup()
    registry = HealthRegistry(MemoryHealthStore(), clock=lambda: NOW)
    router = ProviderRouter(settings, registry, (
        Registration(Scope('freemodel', settings.freemodel_model, 'text'), adapter, billing='free'),
        Registration(Scope('groq', 'test-model', 'text'), backup, billing='free')))
    if code == 'content_policy_violation':
        with pytest.raises(Exception) as err:
            asyncio.run(router.route(request(), TextExtraction))
        assert getattr(err.value, 'code', None) == 'ai_request_refused' and backup.calls == 0
    else:
        assert asyncio.run(router.route(request(), TextExtraction)).scope.provider == 'groq'
        assert asyncio.run(router.route(request(), TextExtraction)).scope.provider == 'groq'
        assert len(calls) == 1
        assert registry.peek(Scope.provider_wide('freemodel')).status != Status.AVAILABLE


def test_recovery_and_synthetic_billing_gates():
    clock = [NOW]
    settings = config()
    budget = MemoryBudget(NOW, 0, clock=lambda: clock[0])
    req = request()
    calls = []
    def handle(_):
        calls.append(1)
        return (httpx.Response(429, json={'error': {'code': 'rate_limit_exceeded'}}, headers={'Retry-After': '10'})
                if len(calls) == 1 else httpx.Response(200, json=response(req)))
    adapter = FreeModelAdapter(settings, budget, transport=httpx.MockTransport(handle))
    registry = HealthRegistry(MemoryHealthStore(), clock=lambda: clock[0])
    router = ProviderRouter(settings, registry, (
        Registration(Scope('freemodel', settings.freemodel_model, 'text'), adapter, billing='free'),))
    with pytest.raises(ProviderUnavailable):
        asyncio.run(router.route(request(False), TextExtraction))
    with pytest.raises(ProviderUnavailable):
        asyncio.run(router.route(req, TextExtraction))
    with pytest.raises(ProviderUnavailable):
        asyncio.run(router.route(req, TextExtraction))
    clock[0] += timedelta(seconds=10)
    assert asyncio.run(router.route(req, TextExtraction)).scope.provider == 'freemodel'
    assert registry.peek(Scope.provider_wide('freemodel')).status == Status.AVAILABLE
    assert len(calls) == 2
    assert not freemodel_registrations(config(enable_freemodel=False), budget)
    assert not freemodel_registrations(config(enable_paid_llm=True), budget)
    assert not freemodel_registrations(config(freemodel_model='paid-model'), budget)
    assert not freemodel_registrations(config(freemodel_account_confirmed_free=False), budget)
    assert not freemodel_registrations(settings, None)


def test_shared_quota_blocks_other_model_until_cycle_reset():
    clock = [NOW]
    budget = MemoryBudget(NOW, 1_000_000, clock=lambda: clock[0])
    registry = HealthRegistry(MemoryHealthStore(), clock=lambda: clock[0])
    calls = []
    req = request()
    def router_for(model):
        settings = config(freemodel_model=model)
        def handle(_):
            calls.append(model)
            return httpx.Response(200, json=response(req, model))
        adapter = FreeModelAdapter(settings, budget, transport=httpx.MockTransport(handle))
        return ProviderRouter(settings, registry, (
            Registration(Scope('freemodel', model, 'text'), adapter, billing='free'),))
    for model in (MODEL, 'glm-5.3-flash'):
        with pytest.raises(ProviderUnavailable):
            asyncio.run(router_for(model).route(req, TextExtraction))
    assert not calls
    clock[0] += timedelta(days=30)
    assert asyncio.run(router_for('glm-5.3-flash').route(req, TextExtraction)).scope.provider == 'freemodel'
    assert calls == ['glm-5.3-flash']


def test_long_retry_after_requires_operator_and_refusal_precedes_model_check():
    _, impact = classify('freemodel', AdapterFailure(status=429, retry_after='999999'), NOW)
    assert impact.status == Status.DISABLED
    req = request()
    body = response(req, 'unexpected-model')
    body['choices'][0]['message']['refusal'] = 'refused'
    budget = MemoryBudget(NOW, 0, clock=lambda: NOW)
    adapter = FreeModelAdapter(config(), budget, transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(adapter.execute(req, TextExtraction))
    assert error.value.kind == 'refusal'


def test_unstructured_response_does_not_trigger_fallback():
    req = request()
    body = response(req)
    body['choices'][0]['message']['content'] = 'Unstructured response'
    adapter = FreeModelAdapter(config(), MemoryBudget(NOW, 0, clock=lambda: NOW),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    backup = Backup()
    router = ProviderRouter(config(), HealthRegistry(MemoryHealthStore()), (
        Registration(Scope('freemodel', MODEL, 'text'), adapter, billing='free'),
        Registration(Scope('groq', 'test-model', 'text'), backup, billing='free')))
    with pytest.raises(ProviderUnavailable):
        asyncio.run(router.route(req, TextExtraction))
    assert backup.calls == 0
