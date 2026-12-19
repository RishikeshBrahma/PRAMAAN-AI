import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import BaseModel, ConfigDict
from fastapi.testclient import TestClient

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import HealthRegistry, Impact, MemoryHealthStore, Scope, Status
from app.ai.providers.router import AdapterResult, ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.core.config import Settings
from app.core.errors import AppError
from app.main import create_app


class Output(BaseModel):
    model_config = ConfigDict(extra='forbid')
    value: int


class Fake:
    is_mock = True

    def __init__(self, result=None, error=None, delay=0):
        self.result = result or AdapterResult({'value': 42})
        self.error = error
        self.delay = delay
        self.calls = 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.result


def settings(**kwargs):
    return Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory', **kwargs)


def setup_router(*items, **options):
    registry = HealthRegistry(MemoryHealthStore())
    regs = tuple(Registration(Scope(provider, 'synthetic-model', capability), adapter, billing=billing)
                 for provider, capability, adapter, billing in items)
    return ProviderRouter(settings(**options), registry, regs), registry


def request(capability='text', **kwargs):
    return RouteRequest(uuid4(), capability, 'synthetic private payload', consent=True, **kwargs)


def route(router, req=None):
    return asyncio.run(router.route(req or request(), Output))


def test_healthy_selection_and_rate_quota_skipping(caplog):
    groq, gemini, openai = Fake(), Fake(), Fake()
    router, registry = setup_router(('groq', 'text', groq, 'free'), ('gemini', 'text', gemini, 'free'),
                                   ('openai', 'text', openai, 'free'))
    assert route(router).scope.provider == 'groq'
    lease, _ = registry.acquire(Scope('groq', 'synthetic-model', 'text'), lease_seconds=5)
    registry.failure(lease, Impact(Status.RATE_LIMITED, 'rate_limited'))
    lease, _ = registry.acquire(Scope('gemini', 'synthetic-model', 'text'), lease_seconds=5)
    registry.failure(lease, Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted'))
    with caplog.at_level('INFO'):
        result = route(router)
    assert result.scope.provider == 'openai' and result.attempts == 1
    assert (groq.calls, gemini.calls, openai.calls) == (1, 0, 1)
    assert 'skipped=cooldown' in caplog.text and 'skipped=quota_reset_unknown' in caplog.text
    assert 'synthetic private payload' not in caplog.text


def test_auth_failure_falls_back_once_and_then_skips():
    groq = Fake(error=AdapterFailure(status=401))
    gemini = Fake()
    router, registry = setup_router(('groq', 'text', groq, 'free'), ('gemini', 'text', gemini, 'free'))
    assert route(router).attempts == 2
    assert route(router).attempts == 1
    assert groq.calls == 1 and gemini.calls == 2
    assert registry.inspect(Scope.provider_wide('groq')).status == Status.AUTH_FAILED


def test_all_unavailable_and_max_attempts():
    a, b = Fake(error=AdapterFailure(status=503)), Fake(error=AdapterFailure(status=429))
    router, registry = setup_router(('groq', 'text', a, 'free'), ('gemini', 'text', b, 'free'))
    for _ in range(2):
        with pytest.raises(ProviderUnavailable) as error:
            route(router)
        assert error.value.status == 503 and error.value.code == 'provider_unavailable'
    assert a.calls == b.calls == 1
    a, b = Fake(error=AdapterFailure(status=503)), Fake()
    router, _ = setup_router(('groq', 'text', a, 'free'), ('gemini', 'text', b, 'free'), llm_max_calls=1)
    with pytest.raises(ProviderUnavailable):
        route(router)
    assert a.calls == 1 and b.calls == 0


def test_voice_and_vision_are_separate():
    groq, gemini, sarvam = Fake(), Fake(), Fake()
    router, _ = setup_router(('groq', 'text', groq, 'free'), ('gemini', 'vision', gemini, 'free'),
                             ('sarvam', 'stt', sarvam, 'free'))
    assert route(router, request('stt')).scope.provider == 'sarvam'
    assert route(router, request('vision')).scope.provider == 'gemini'
    assert route(router).scope.provider == 'groq'
    with pytest.raises(ProviderUnavailable):
        route(router, request('tts'))
    assert (groq.calls, gemini.calls, sarvam.calls) == (1, 1, 1)


def test_provider_wide_quota_blocks_other_models_and_capabilities():
    text = Fake(error=AdapterFailure(status=429, code='insufficient_quota'))
    vision = Fake()
    router, registry = setup_router(('openai', 'text', text, 'free'), ('openai', 'vision', vision, 'free'))
    with pytest.raises(ProviderUnavailable):
        route(router)
    assert registry.inspect(Scope.provider_wide('openai')).status == Status.QUOTA_EXHAUSTED
    with pytest.raises(ProviderUnavailable):
        route(router, request('vision'))
    assert vision.calls == 0
    registry.admin(Scope.provider_wide('openai'), disabled=False)
    assert route(router, request('vision')).scope.provider == 'openai'


def test_one_provider_wide_recovery_across_capabilities():
    now = datetime.now(timezone.utc)
    clock = [now]
    registry = HealthRegistry(MemoryHealthStore(), clock=lambda: clock[0])
    global_scope = Scope.provider_wide('groq')
    lease, _ = registry.acquire(global_scope, lease_seconds=5)
    registry.failure(lease, Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted', quota_reset_at=now + timedelta(seconds=1)))
    clock[0] += timedelta(seconds=2)

    async def exercise():
        started, finish = asyncio.Event(), asyncio.Event()

        class Slow(Fake):
            async def execute(self, request, schema):
                self.calls += 1
                started.set()
                await finish.wait()
                return self.result

        text, vision = Slow(), Fake()
        router = ProviderRouter(settings(), registry, (
            Registration(Scope('groq', 'text-model', 'text'), text, billing='free'),
            Registration(Scope('groq', 'vision-model', 'vision'), vision, billing='free')))
        first = asyncio.create_task(router.route(request(), Output))
        await started.wait()
        with pytest.raises(ProviderUnavailable):
            await router.route(request('vision'), Output)
        finish.set()
        assert (await first).scope.provider == 'groq'
        assert text.calls == 1 and vision.calls == 0

    asyncio.run(exercise())


def test_paid_unconsented_and_non_mock_providers_never_called():
    paid, unknown, live = Fake(), Fake(), Fake()
    live.is_mock = False
    router, _ = setup_router(('groq', 'text', paid, 'paid'), ('gemini', 'text', unknown, 'unknown'),
                             ('openai', 'text', live, 'free'))
    with pytest.raises(ProviderUnavailable):
        route(router)
    assert paid.calls == unknown.calls == live.calls == 0
    free = Fake()
    router, _ = setup_router(('groq', 'text', free, 'free'))
    with pytest.raises(ProviderUnavailable):
        route(router, RouteRequest(uuid4(), 'text', 'private', consent=False))
    assert free.calls == 0
    with pytest.raises(ValueError):
        settings(enable_paid_llm=True)


@pytest.mark.parametrize('failure,status', [(AdapterFailure(kind='invalid_input'), 422),
    (AdapterFailure(status=400), 422), (AdapterFailure(kind='refusal'), 403)])
def test_invalid_requests_and_refusals_do_not_poison_or_fallback(failure, status):
    a, b = Fake(error=failure), Fake()
    router, registry = setup_router(('groq', 'text', a, 'free'), ('gemini', 'text', b, 'free'))
    with pytest.raises(AppError) as error:
        route(router)
    assert error.value.status == status
    assert registry.inspect(Scope('groq', 'synthetic-model', 'text')).status == Status.AVAILABLE
    assert b.calls == 0


def test_invalid_output_falls_back_without_poisoning_and_rejects_unknown_sources():
    a = Fake(result=AdapterResult({'value': 'bad'}))
    b = Fake()
    router, registry = setup_router(('groq', 'text', a, 'free'), ('gemini', 'text', b, 'free'))
    assert route(router).scope.provider == 'gemini'
    assert registry.inspect(Scope('groq', 'synthetic-model', 'text')).status == Status.AVAILABLE
    source = uuid4()
    a.result = AdapterResult({'value': 1}, (uuid4(),))
    b.result = AdapterResult({'value': 2}, (source,))
    assert route(router, request(source_ids=(source,))).value.value == 2
    assert a.calls == 2


def test_deadline_and_unexpected_errors_do_not_leak(caplog):
    a, b = Fake(delay=1), Fake(delay=1)
    router, _ = setup_router(('groq', 'text', a, 'free'), ('gemini', 'text', b, 'free'),
                             llm_text_deadline_seconds=0.03)
    with pytest.raises(ProviderUnavailable):
        route(router)
    assert a.calls == 1 and b.calls <= 1
    a = Fake(error=RuntimeError('synthetic-secret-marker'))
    router, _ = setup_router(('groq', 'text', a, 'free'))
    with caplog.at_level('INFO'), pytest.raises(ProviderUnavailable):
        route(router)
    assert 'synthetic-secret-marker' not in caplog.text


def test_attempt_timeout_degrades_provider_and_allows_fallback():
    a, b = Fake(delay=1), Fake()
    router, registry = setup_router(('groq', 'text', a, 'free'), ('gemini', 'text', b, 'free'),
                                    provider_attempt_timeout_seconds=0.01, llm_text_deadline_seconds=1)
    assert route(router).scope.provider == 'gemini'
    assert registry.inspect(Scope('groq', 'synthetic-model', 'text')).status == Status.DEGRADED


def test_orders_and_scope_validation():
    with pytest.raises(ValueError):
        setup_router(llm_text_order='groq,groq')
    with pytest.raises(ValueError):
        Scope('groq', 'sk-synthetic-secret', 'text')
    with pytest.raises(ValueError):
        setup_router(('groq', 'text', Fake(), 'free'), ('groq', 'text', Fake(), 'free'))


def test_unavailable_router_uses_existing_error_envelope():
    app = create_app(settings())

    @app.get('/synthetic-ai-test')
    async def synthetic_ai():
        return await app.state.provider_router.route(request(), Output)

    with TestClient(app) as client:
        response = client.get('/synthetic-ai-test')
        assert response.status_code == 503 and response.json()['code'] == 'provider_unavailable'
        assert client.get('/api/v1/health').status_code == 200


def test_registry_failure_fails_closed():
    class BrokenStore:
        def locked(self, scope, now):
            raise RuntimeError('synthetic-secret-marker')

    adapter = Fake()
    router = ProviderRouter(settings(), HealthRegistry(BrokenStore()),
        (Registration(Scope('groq', 'synthetic-model', 'text'), adapter, billing='free'),))
    with pytest.raises(ProviderUnavailable):
        route(router)
    assert adapter.calls == 0
