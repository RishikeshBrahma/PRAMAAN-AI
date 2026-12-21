import asyncio
from uuid import uuid4

import pytest

from app.ai.observability import safe_attributes
from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import AdapterResult, ProviderRouter, Registration, RouteRequest
from app.ai.providers.text import TextExtraction
from app.core.errors import AppError
from app.privacy import TaskPolicy, permitted_scopes


class Adapter:
    is_mock = True

    def __init__(self, failure=None):
        self.failure = failure
        self.calls = 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.failure:
            raise self.failure
        return AdapterResult({'candidates': []})


def test_consent_scope_billing_and_refusal_do_not_leak(settings, caplog):
    first, second = Adapter(AdapterFailure(status=429, code='quota_exhausted')), Adapter()
    scopes = (Scope('groq', 'synthetic', 'text'), Scope('gemini', 'synthetic', 'text'))
    router = ProviderRouter(settings.model_copy(update={'llm_text_order': 'groq,gemini'}),
                            HealthRegistry(MemoryHealthStore()), (Registration(scopes[0], first, billing='free'),
                                               Registration(scopes[1], second, billing='paid')))
    policy = TaskPolicy(required=('length',), providers=(('groq', 'text'),))
    approved = permitted_scopes(router, policy, 'text')
    marker = 'synthetic-private-payload'

    def request(consent=True, scopes=approved):
        return RouteRequest(uuid4(), 'text', marker, consent=consent, approved_scopes=scopes)

    for req in (request(False), request(scopes=())):
        with pytest.raises(AppError):
            asyncio.run(router.route(req, TextExtraction))
    assert first.calls == second.calls == 0
    with pytest.raises(AppError):
        asyncio.run(router.route(request(), TextExtraction))
    assert first.calls == 1 and second.calls == 0
    router.registry = HealthRegistry(MemoryHealthStore())
    with pytest.raises(AppError):
        asyncio.run(router.route(request(scopes=scopes), TextExtraction))
    assert first.calls == 2 and second.calls == 0
    # A fresh registry permits testing refusal independently of the quota state.
    first.failure = AdapterFailure(kind='refusal')
    router.registry = HealthRegistry(MemoryHealthStore())
    with pytest.raises(AppError) as error:
        asyncio.run(router.route(request(scopes=scopes), TextExtraction))
    assert error.value.code == 'ai_request_refused'
    assert first.calls == 3 and second.calls == 0
    assert marker not in caplog.text
    assert marker not in str(safe_attributes({'prompt': marker, 'reason': marker}))
