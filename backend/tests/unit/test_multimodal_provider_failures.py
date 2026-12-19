import asyncio
from uuid import uuid4

import pytest
from pydantic import BaseModel

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope, Status
from app.ai.providers.router import AdapterResult, ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.core.config import Settings


class Result(BaseModel):
    value: int


class Adapter:
    is_mock = True

    def __init__(self, failure=None):
        self.failure, self.calls = failure, 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.failure:
            raise self.failure
        return AdapterResult({'value': 12})


@pytest.mark.parametrize('failure,status,scope', [
    (AdapterFailure(status=429, code='quota_exhausted'), Status.QUOTA_EXHAUSTED, 'all'),
    (AdapterFailure(status=429, retry_after='60'), Status.RATE_LIMITED, 'text'),
    (AdapterFailure(status=401), Status.AUTH_FAILED, 'all'),
    (AdapterFailure(kind='timeout'), Status.DEGRADED, 'text'),
])
def test_injected_failure_skips_unhealthy_provider(failure, status, scope):
    settings = Settings(_env_file=None, app_env='test', ai_mode='mock', enable_paid_llm=False,
                        enable_future_agi=False)
    first, fallback = Adapter(failure), Adapter()
    registry = HealthRegistry(MemoryHealthStore())
    router = ProviderRouter(settings, registry, (
        Registration(Scope('groq', 'synthetic', 'text'), first, billing='free'),
        Registration(Scope('gemini', 'synthetic', 'text'), fallback, billing='free')))
    request = RouteRequest(uuid4(), 'text', 'synthetic', consent=True)
    assert asyncio.run(router.route(request, Result)).scope.provider == 'gemini'
    checked = Scope.provider_wide('groq') if scope == 'all' else Scope('groq', 'synthetic', 'text')
    assert registry.inspect(checked).status == status
    assert asyncio.run(router.route(request, Result)).scope.provider == 'gemini'
    assert first.calls == 1 and fallback.calls == 2


def test_all_unavailable_preserves_no_result():
    settings = Settings(_env_file=None, app_env='test', ai_mode='mock', enable_paid_llm=False,
                        enable_future_agi=False)
    first, second = Adapter(AdapterFailure(status=401)), Adapter(AdapterFailure(status=429, retry_after='60'))
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), (
        Registration(Scope('groq', 'synthetic', 'text'), first, billing='free'),
        Registration(Scope('gemini', 'synthetic', 'text'), second, billing='free')))
    for _ in range(2):
        with pytest.raises(ProviderUnavailable):
            asyncio.run(router.route(RouteRequest(uuid4(), 'text', 'synthetic', consent=True), Result))
    assert first.calls == second.calls == 1
