"""One bounded synthetic extraction smoke. No hosted tracing or paid providers."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.ai.providers.freemodel import freemodel_registrations
from app.ai.providers.freemodel_budget import MemoryBudget, MODEL_MULTIPLIERS
from app.ai.providers.health import HealthRegistry, MemoryHealthStore
from app.ai.providers.router import ProviderRouter, RouteRequest
from app.ai.providers.text import TextExtraction, TextInput, TextSource
from app.core.config import get_settings
from app.core.errors import AppError
from app.intelligence.normalization import normalize
from app.intelligence.schemas import FieldSpec

from .runner import HERE, load_cases

DEST = HERE / 'results-v1.0.0-phase6.8.4.json'


def initial():
    rows = []
    for case in load_cases():
        if case.required_execution_mode != 'real_inference':
            continue
        speech = case.category == 'multilingual_speech'
        rows.append(dict(case_id=case.case_id, category=case.category, status='blocked' if speech else 'pending',
            execution_mode='not_executed', actual_output=None, latency_ms=None, trace_id=None,
            provider=None, model=None, usage=None, checks=None, failure_reason=(
                'Sarvam key and verified free balance unavailable; synthetic speech audio unavailable'
                if speech else 'Awaiting extraction smoke and speech smoke verification')))
    return dict(dataset_version='1.0.0', application_version='1.1.0+phase6.8.4',
                scope='14 previously pending inference cases', results=rows)


async def smoke(settings, case, budget):
    regs = freemodel_registrations(settings, budget)
    if len(regs) != 1:
        raise ValueError('FreeModel registration unavailable')
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), regs)
    source_id = uuid5(NAMESPACE_URL, 'pramaan:synthetic:' + case.case_id)
    request = RouteRequest(uuid4(), 'text', TextInput(
        sources=(TextSource(id=source_id, text=case.input['text']),), field_keys=('length',)),
        (source_id,), consent=True, synthetic=True, max_attempts=1)
    started = perf_counter()
    actual, checks, reason = None, {}, None
    try:
        response = await router.route(request, TextExtraction)
        candidates = response.value.candidates
        actual = [c.model_dump(mode='json') for c in candidates]
        expected = case.expected_output
        field = FieldSpec(key='length', kind='number', unit='m')
        normalized = [normalize(c.value, c.unit, field) for c in candidates]
        checks = dict(schema_compliance=True, single_supported_field=len(candidates) == 1
            and candidates[0].field_key == expected['field_key'],
            field_correctness=len(candidates) == 1 and candidates[0].value == expected['value']
            and candidates[0].unit == expected['unit'],
            unit_normalization=len(normalized) == 1 and normalized[0].value == expected['normalized_value']
            and normalized[0].unit == expected['normalized_unit'],
            source_attribution=len(candidates) == 1 and candidates[0].source_id == str(source_id)
            and candidates[0].locator is None,
            unsupported_observations=len(candidates) == 1 and candidates[0].field_key == 'length'
            and candidates[0].value == expected['value'] and candidates[0].unit == expected['unit'])
        status = 'pass' if all(checks.values()) else 'fail'
        reason = None if status == 'pass' else 'Reference mismatch'
    except AppError as error:
        status, reason = 'blocked', error.code
    except Exception as error:
        status, reason = 'blocked', type(error).__name__
    report = router.observability.recent()
    route = report[0] if report else None
    return dict(status=status, execution_mode='real_inference_attempt', actual_output=actual,
        latency_ms=round((perf_counter() - started) * 1000, 2),
        trace_id=str(route.trace_id) if route else None, provider=route.selected_provider if route else None,
        model=settings.freemodel_model, usage=[dict(input_tokens=a.input_tokens, output_tokens=a.output_tokens)
            for a in route.attempts] if route else None, checks=checks, failure_reason=reason,
        attempts=[dict(provider=a.provider, outcome=a.outcome, latency_ms=a.latency_ms)
                  for a in route.attempts] if route else [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute-extraction-smoke', action='store_true')
    parser.add_argument('--verified-free-snapshot', action='store_true')
    args = parser.parse_args()
    if not args.execute_extraction_smoke or not args.verified_free_snapshot:
        parser.error('Explicit execution and a current verified free dashboard snapshot are required')
    logging.disable(logging.CRITICAL)
    base = get_settings()
    if (base.enable_paid_llm or not base.freemodel_api_key or base.freemodel_model not in MODEL_MULTIPLIERS
            or base.freemodel_base_url.rstrip('/') != 'https://freemodel.in/v1'):
        raise ValueError('Unsafe or incomplete configuration')
    # Process-local, single request budget. Snapshot is valid only for this run.
    now = datetime.now(timezone.utc)
    settings = base.model_copy(update=dict(ai_mode='live', enable_live_llm=True,
        enable_paid_llm=False, enable_freemodel=True, freemodel_account_confirmed_free=True,
        enable_future_agi=False, enable_live_speech=False, enable_live_vision=False,
        llm_text_order='freemodel', provider_free_tier_allowlist='freemodel', llm_max_calls=1))
    payload = initial()
    case = next(c for c in load_cases() if c.case_id == 'observation_extraction-01')
    row = next(r for r in payload['results'] if r['case_id'] == case.case_id)
    row.update(status='blocked', failure_reason='Attempt started; inspect receipt before any rerun')
    # Exclusive creation prevents accidental repeated requests.
    with DEST.open('x', encoding='utf8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    result = asyncio.run(smoke(settings, case, MemoryBudget(now, 0)))
    row.update(result)
    payload['execution_scope'] = 'One FreeModel text smoke; all other live cases held'
    DEST.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print('Extraction smoke:', result['status'], result['failure_reason'] or 'checks passed')


if __name__ == '__main__':
    main()

