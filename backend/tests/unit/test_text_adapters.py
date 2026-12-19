import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.ai.providers.failures import AdapterFailure, classify
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Provider, Scope, Status
from app.ai.providers.router import ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.ai.providers.text import TextAdapter, TextExtraction, TextInput, TextSource, text_registrations
from app.core.config import Settings
from datetime import datetime, timezone


def settings(**kwargs):
    return Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
                    **kwargs)


def sample():
    source = uuid4()
    content = TextInput(sources=(TextSource(id=source, text='Synthetic length is 12 m.'),),
                        field_keys=('length',))
    request = RouteRequest(uuid4(), 'text', content, (source,), consent=True)
    candidate = {'field_key': 'length', 'value': 12, 'unit': 'm', 'source_id': str(source),
                 'locator': None, 'uncertain': False}
    return request, candidate


def response(provider, candidates):
    content = json.dumps({'candidates': candidates})
    if provider == 'gemini':
        return {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': content}]}}],
                'usageMetadata': {'promptTokenCount': 10, 'candidatesTokenCount': 5}}
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 5}}


@pytest.mark.parametrize('provider', ['groq', 'gemini', 'openai'])
def test_structured_requests_and_usage(provider):
    request, candidate = sample()
    seen = []

    def handle(http_request):
        seen.append(http_request)
        body = json.loads(http_request.content)
        if provider == 'gemini':
            assert http_request.headers['x-goog-api-key'] == 'synthetic-key'
            assert body['generationConfig']['responseMimeType'] == 'application/json'
            assert body['generationConfig']['responseJsonSchema']['additionalProperties'] is False
        else:
            assert http_request.headers['authorization'] == 'Bearer synthetic-key'
            assert body['response_format']['json_schema']['strict'] is True
            assert body['model'] == 'synthetic-model'
            if provider == 'openai':
                assert body['store'] is False
        return httpx.Response(200, json=response(provider, [candidate]))

    adapter = TextAdapter(provider, 'synthetic-model', SecretStr('synthetic-key'),
                          transport=httpx.MockTransport(handle))
    result = asyncio.run(adapter.execute(request, TextExtraction))
    assert isinstance(result.payload, dict) and result.payload['candidates'][0] == candidate
    assert result.source_ids == request.source_ids
    assert result.usage is not None
    assert result.usage.input_tokens == 10 and result.usage.output_tokens == 5
    assert result.usage.estimated_cost_usd is None
    assert len(seen) == 1


@pytest.mark.parametrize('change', ['source', 'field', 'invalid_json', 'extra', 'locator'])
def test_invalid_output_never_becomes_an_observation(change):
    request, candidate = sample()
    if change == 'source':
        candidate['source_id'] = str(uuid4())
    elif change == 'field':
        candidate['field_key'] = 'invented'
    elif change == 'extra':
        candidate['unexpected'] = 'synthetic'
    elif change == 'locator':
        candidate['locator'] = 'invented page'
    body = response('groq', [candidate])
    if change == 'invalid_json':
        body['choices'][0]['message']['content'] = 'not json'
    adapter = TextAdapter('groq', 'synthetic-model', SecretStr('synthetic-key'),
                          transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(adapter.execute(request, TextExtraction))
    assert error.value.kind == 'invalid_output'


@pytest.mark.parametrize('provider,body', [
    ('openai', {'choices': [{'finish_reason': 'stop', 'message': {'refusal': 'synthetic-private'}}]}),
    ('groq', {'choices': [{'finish_reason': 'content_filter', 'message': {}}]}),
    ('gemini', {'promptFeedback': {'blockReason': 'SAFETY'}}),
])
def test_refusals_stop_without_leaking(provider, body):
    request, _ = sample()
    adapter = TextAdapter(provider, 'synthetic-model', SecretStr('synthetic-key'),
                          transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(adapter.execute(request, TextExtraction))
    assert error.value.kind == 'refusal'
    assert 'synthetic-private' not in str(error.value)


def test_http_errors_and_timeout_are_sanitized():
    request, _ = sample()
    adapter = TextAdapter('openai', 'synthetic-model', SecretStr('synthetic-key'),
        transport=httpx.MockTransport(lambda _: httpx.Response(429, headers={'Retry-After': '60'},
                                     json={'error': {'code': 'insufficient_quota', 'message': 'synthetic-private'}})))
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(adapter.execute(request, TextExtraction))
    _, impact = classify('openai', error.value, datetime.now(timezone.utc))
    assert impact is not None and impact.status == Status.QUOTA_EXHAUSTED
    assert error.value.retry_after == '60' and 'synthetic-private' not in str(error.value)

    gemini = TextAdapter('gemini', 'synthetic-model', SecretStr('synthetic-key'),
        transport=httpx.MockTransport(lambda _: httpx.Response(429, json={
            'error': {'code': 429, 'status': 'RESOURCE_EXHAUSTED', 'message': 'synthetic-private'}})))
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(gemini.execute(request, TextExtraction))
    assert error.value.code == 'RESOURCE_EXHAUSTED'
    assert 'synthetic-private' not in str(error.value)

    def timeout(req):
        raise httpx.ReadTimeout('synthetic-private', request=req)

    adapter.transport = httpx.MockTransport(timeout)
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(adapter.execute(request, TextExtraction))
    assert error.value.kind == 'timeout' and 'synthetic-private' not in str(error.value)


def test_invalid_input_does_not_call_transport():
    request, _ = sample()
    calls = []
    def unexpected(req):
        calls.append(req)
        return httpx.Response(500)

    adapter = TextAdapter('groq', 'synthetic-model', SecretStr('synthetic-key'),
                          transport=httpx.MockTransport(unexpected))
    bad = RouteRequest(request.request_id, 'text', request.content, (uuid4(),), consent=True)
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(adapter.execute(bad, TextExtraction))
    assert error.value.kind == 'invalid_input' and not calls
    with pytest.raises(ValidationError):
        TextInput(sources=(TextSource(id=uuid4(), text='x'),), field_keys=('',))
    direct = TextAdapter('groq', 'synthetic-model', SecretStr('synthetic-key'))
    with pytest.raises(AdapterFailure) as error:
        asyncio.run(direct.execute(request, TextExtraction))
    assert error.value.kind == 'invalid_input'


def test_router_fallback_empty_result_and_billing_gates(caplog):
    request, _ = sample()
    calls = []

    def limited(req):
        calls.append('groq')
        return httpx.Response(429, headers={'Retry-After': '60'}, json={'error': {'code': 'rate_limit_exceeded'}})

    def empty(req):
        calls.append('gemini')
        return httpx.Response(200, json=response('gemini', []))

    config = settings(ai_mode='live', enable_live_llm=True, provider_free_tier_allowlist='groq,gemini')
    registry = HealthRegistry(MemoryHealthStore())
    providers: tuple[Provider, ...] = ('groq', 'gemini')
    regs = tuple(Registration(Scope(p, 'synthetic-model', 'text'),
        TextAdapter(p, 'synthetic-model', SecretStr('synthetic-key'), transport=httpx.MockTransport(handler)),
        billing='free') for p, handler in zip(providers, (limited, empty)))
    router = ProviderRouter(config, registry, regs)
    caplog.set_level('INFO')
    result = asyncio.run(router.route(request, TextExtraction))
    assert result.scope.provider == 'gemini' and isinstance(result.value, TextExtraction) and result.value.candidates == []
    assert result.attempts == 2 and result.usage is not None and result.usage.input_tokens == 10
    assert calls == ['groq', 'gemini']
    assert registry.inspect(regs[0].scope).status == Status.RATE_LIMITED
    assert 'synthetic-key' not in caplog.text and 'Synthetic length' not in caplog.text
    with pytest.raises(ProviderUnavailable):
        asyncio.run(ProviderRouter(settings(), registry, regs).route(request, TextExtraction))


def test_registration_requires_opt_in_and_billing_is_explicit():
    key = SecretStr('synthetic-key')
    options = {'groq_api_key': key, 'groq_text_model': 'synthetic-model', 'groq_text_billing': 'free'}
    assert text_registrations(settings(**options)) == ()
    with pytest.raises(ValidationError):
        settings(ai_mode='live', **options)
    regs = text_registrations(settings(ai_mode='live', enable_live_llm=True, **options))
    assert len(regs) == 1 and not regs[0].adapter.is_mock and regs[0].billing == 'free'
    request, _ = sample()
    with pytest.raises(ProviderUnavailable):
        asyncio.run(ProviderRouter(settings(ai_mode='live', enable_live_llm=True),
                                  HealthRegistry(MemoryHealthStore()), regs).route(request, TextExtraction))
    paid = Registration(Scope('openai', 'synthetic-model', 'text'),
        TextAdapter('openai', 'synthetic-model', key, transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json=response('openai', [])))), billing='paid')
    live = settings(ai_mode='live', enable_live_llm=True)
    with pytest.raises(ProviderUnavailable):
        asyncio.run(ProviderRouter(live, HealthRegistry(MemoryHealthStore()), (paid,)).route(request, TextExtraction))
    approved = settings(ai_mode='live', enable_live_llm=True, enable_paid_llm=True)
    result = asyncio.run(ProviderRouter(approved, HealthRegistry(MemoryHealthStore()), (paid,)).route(request, TextExtraction))
    assert result.scope.provider == 'openai'
