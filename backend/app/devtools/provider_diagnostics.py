"""Generate a sanitized offline report using the real router and fake adapters."""
import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Provider, Scope
from app.ai.providers.router import AdapterResult, ProviderRouter, Registration, RouteRequest
from app.core.config import Settings
from app.core.errors import AppError


class Output(BaseModel):
    value: int


class FakeAdapter:
    is_mock = True

    def __init__(self, failure=None):
        self.failure = failure
        self.calls = 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.failure:
            raise self.failure
        return AdapterResult({'value': 1})


async def scenarios():
    settings = Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
                        ai_mode='mock', enable_paid_llm=False, llm_text_order='groq,gemini,openai',
                        llm_vision_order='gemini,openai,groq', voice_provider_order='sarvam')
    results = []
    providers: tuple[Provider, ...] = ('groq', 'gemini', 'openai')
    for name, failures, billing in (
        ('healthy', {}, 'free'),
        ('rate_limited_fallback', {'groq': AdapterFailure(status=429, retry_after='60')}, 'free'),
        ('quota_exhausted_fallback', {'groq': AdapterFailure(status=429, code='quota_exhausted')}, 'free'),
        ('all_unavailable', {p: AdapterFailure(status=503) for p in providers}, 'free'),
        ('paid_blocked', {}, 'paid'),
    ):
        adapters = {p: FakeAdapter(failures.get(p)) for p in providers}
        router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), tuple(
            Registration(Scope(p, 'synthetic-model', 'text'), adapter, billing=billing)
            for p, adapter in adapters.items()))
        try:
            result = await router.route(RouteRequest(uuid4(), 'text', None, consent=True), Output)
            selected, outcome = result.scope.provider, 'success'
        except AppError:
            selected, outcome = None, 'unavailable'
        results.append({'scenario': name, 'selected_provider': selected,
                        'attempts': sum(a.calls for a in adapters.values()), 'outcome': outcome})
    return {'mode': 'offline_mock', 'scenarios': results}


def main():
    parser = argparse.ArgumentParser(description='Run offline mock provider diagnostics')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = json.dumps(asyncio.run(scenarios()), indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding='utf-8')
    else:
        print(report, end='')


if __name__ == '__main__':
    main()
