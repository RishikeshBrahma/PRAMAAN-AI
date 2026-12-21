"""Inspect text configuration offline. Live checks require explicit, bounded approval."""
import argparse
import asyncio
import json
from uuid import uuid4

from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.health_postgres import PostgresHealthStore
from app.ai.providers.freemodel import FREE_MODELS, freemodel_registrations
from app.ai.providers.freemodel_budget import PostgresBudget
from app.ai.providers.router import ProviderRouter, RouteRequest
from app.ai.providers.text import TextExtraction, TextInput, TextSource, text_registrations
from app.core.config import get_settings
from app.core.errors import AppError
from app.database.engine import make_engine, make_session_factory

# Documentation examples only. Account access and schema support require a live check.
DOCUMENTED = {'groq': {'openai/gpt-oss-20b', 'openai/gpt-oss-120b'},
              'gemini': {'gemini-3.5-flash-lite'}, 'openai': {'gpt-5.4-mini'}}
SYNTHETIC = 'Synthetic length is 12 m.'


def inspect_config(settings):
    rows = []
    for provider in ('groq', 'gemini', 'openai'):
        key = getattr(settings, provider + '_api_key')
        model = getattr(settings, provider + '_text_model')
        billing = getattr(settings, provider + '_text_billing')
        try:
            scope = Scope(provider, model, 'text') if model else None
        except ValueError:
            scope = None
        rows.append({'provider': provider, 'key_configured': bool(key and key.get_secret_value()),
            'model_fingerprint': scope.log_id().split(':')[-1] if scope else None,
            'model_syntax_valid': bool(scope), 'documented_example': bool(scope and model in DOCUMENTED[provider]),
            'billing': billing, 'live_verified': False})
    rows.append({'provider': 'freemodel',
        'key_configured': bool(settings.freemodel_api_key and settings.freemodel_api_key.get_secret_value()),
        'model_allowlisted': settings.freemodel_model in FREE_MODELS,
        'account_confirmed_free': settings.freemodel_account_confirmed_free,
        'cycle_configured': settings.freemodel_cycle_anchor is not None and settings.freemodel_initial_used_tokens is not None,
        'enabled': settings.enable_freemodel, 'live_verified': False})
    return rows


async def live_check(settings, provider, model, approval_data, max_requests, approve_charge):
    if (settings.ai_mode != 'live' or not settings.enable_live_llm or not approve_charge
            or approval_data != 'synthetic-length-v1' or max_requests != 1
            or model != (settings.freemodel_model if provider == 'freemodel' else getattr(settings, provider + '_text_model'))):
        raise ValueError('Explicit live approval and matching configuration are required')
    engine = make_engine(settings) if settings.persistence_mode == 'postgres' else None
    try:
        budget = None
        if (engine and settings.freemodel_cycle_anchor is not None
                and settings.freemodel_initial_used_tokens is not None):
            budget = PostgresBudget(make_session_factory(engine), settings.freemodel_cycle_anchor,
                                    settings.freemodel_initial_used_tokens)
        registrations = tuple(r for r in text_registrations(settings) + freemodel_registrations(settings, budget)
                              if r.scope.provider == provider)
        if len(registrations) != 1:
            raise ValueError('Provider configuration is incomplete')
        store = PostgresHealthStore(make_session_factory(engine)) if engine else MemoryHealthStore()
        config = settings.model_copy(update={'llm_text_order': provider, 'llm_max_calls': 1})
        router = ProviderRouter(config, HealthRegistry(store), registrations)
        source_id = uuid4()
        request = RouteRequest(uuid4(), 'text', TextInput(
            sources=(TextSource(id=source_id, text=SYNTHETIC),), field_keys=('length',)), (source_id,),
            consent=True, synthetic=True)
        try:
            result = await router.route(request, TextExtraction)
        except AppError:
            reports = router.observability.recent()
            report = reports[-1] if reports else None
            return {'provider': provider, 'outcome': 'unavailable',
                    'report': report.model_dump(mode='json') if report else None}
        valid = isinstance(result.value, TextExtraction) and any(
            c.field_key == 'length' and c.value == 12 and c.unit == 'm'
            and c.source_id == str(source_id) for c in result.value.candidates)
        return {'provider': result.scope.provider, 'model_fingerprint': result.scope.log_id().split(':')[-1],
                'outcome': 'verified' if valid else 'unexpected_output', 'attempts': result.attempts, 'latency_ms': round(result.latency_ms, 1),
                'trace_id': str(result.trace_id), 'usage': vars(result.usage) if result.usage else None}
    finally:
        if engine:
            engine.dispose()


def main():
    parser = argparse.ArgumentParser(description='Offline configuration inspection by default')
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--provider', choices=('groq', 'gemini', 'openai', 'freemodel'))
    parser.add_argument('--model')
    parser.add_argument('--approve-data', choices=('synthetic-length-v1',))
    parser.add_argument('--max-requests', type=int)
    parser.add_argument('--approve-potential-charge', action='store_true')
    args = parser.parse_args()
    try:
        settings = get_settings()
        if not args.live:
            result = {'mode': 'offline', 'providers': inspect_config(settings)}
        else:
            if not args.provider or not args.model:
                raise ValueError('Explicit provider and model required')
            result = asyncio.run(live_check(settings, args.provider, args.model, args.approve_data,
                                            args.max_requests, args.approve_potential_charge))
        print(json.dumps(result, indent=2))
    except (ValueError, AppError):
        print('Verification blocked or unavailable. Check configuration and approval.')
        raise SystemExit(1) from None
    except Exception:
        print('Verification failed. No provider details were printed.')
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
