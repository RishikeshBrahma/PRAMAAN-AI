"""Offline only. No hosted client, model credentials, recordings or live execution mode."""
import asyncio
import json
import struct
from collections import Counter
from time import perf_counter_ns
from uuid import UUID, uuid4

import cv2
import httpx
import numpy as np
from pydantic import SecretStr, TypeAdapter

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import AdapterResult, ProviderRouter, Registration, RouteRequest
from app.ai.providers.text import TextAdapter, TextExtraction, TextInput, TextSource
from app.core.config import Settings
from app.core.errors import AppError
from app.intelligence import quality, workflow
from app.intelligence.normalization import normalize
from app.intelligence.schemas import FieldSpec
from app.privacy import reject_sensitive, task_policy
from app.task_packs.simulated.rectangle import rectangle

from .build_dataset import HERE, build
from .comparison import adaptive, compare, prepare
from .schema import Case, Result, VERSION, CATEGORY_COUNTS

APPLICATION = '1.1.0+phase6.8.3'


def load_cases():
    cases = TypeAdapter(list[Case]).validate_json((HERE / f'dataset-v{VERSION}.json').read_bytes())
    if cases != build() or Counter(c.category for c in cases) != CATEGORY_COUNTS:
        raise ValueError('Dataset does not match the versioned synthetic generator')
    return cases


def adapter(data):
    source = TextSource(id=UUID(int=1), text=data['synthetic_text'])
    content = TextInput(sources=(source,), field_keys=('length',))
    candidate = dict(field_key='length', value=150, unit='cm', source_id=str(source.id),
                     locator=None, uncertain=True)
    mutation = data['mutation']
    if mutation == 'unknown_source':
        candidate['source_id'] = str(UUID(int=2))
    elif mutation == 'unknown_field':
        candidate['field_key'] = 'other'
    elif mutation == 'invalid_schema':
        del candidate['uncertain']

    def respond(request):
        message = {'content': json.dumps({'candidates': [candidate]})}
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': message}]})

    client = TextAdapter('groq', 'synthetic', SecretStr('offline'), transport=httpx.MockTransport(respond))
    request = RouteRequest(uuid4(), 'text', content, (source.id,), consent=True, synthetic=True)
    try:
        result = asyncio.run(client.execute(request, TextExtraction))
    except AdapterFailure as error:
        return dict(accepted=False, reason=error.kind)
    item = TextExtraction.model_validate(result.payload).candidates[0]
    field = FieldSpec.model_validate(rectangle().fields[0])
    value = normalize(item.value, item.unit, field)
    return dict(accepted=True, normalized_value=value.value, unit=value.unit,
                source_integrity=result.source_ids == (source.id,) and item.source_id == str(source.id),
                field_key=item.field_key)


class Scripted:
    is_mock = True

    def __init__(self, outcome):
        self.outcome = outcome

    async def execute(self, request, schema):
        if self.outcome == 'success':
            return AdapterResult({'candidates': []})
        raise AdapterFailure(**{
            'rate_limit': {'status': 429}, 'quota': {'status': 429, 'code': 'insufficient_quota'},
            'auth': {'status': 401}, 'timeout': {'kind': 'timeout'}, 'refusal': {'kind': 'refusal'}
        }[self.outcome])


def route(data):
    settings = Settings(_env_file=None, app_env='test', ai_mode='mock', enable_future_agi=False,
        enable_live_llm=False, enable_paid_llm=False, enable_freemodel=False,
        auth_mode='mock', persistence_mode='memory', llm_text_order='groq,gemini')
    regs = tuple(Registration(Scope(provider, 'synthetic', 'text'), Scripted(data[key]), billing='free')
                 for provider, key in [('groq', 'first'), ('gemini', 'second')])
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), regs)
    try:
        asyncio.run(router.route(RouteRequest(uuid4(), 'text', 'synthetic', consent=True,
                                              synthetic=True), TextExtraction))
        outcome = 'success'
    except AppError as error:
        outcome = error.code
    report = router.observability.recent()[0]
    return dict(outcome=outcome, attempts=[a.provider for a in report.attempts],
                attempt_outcomes=[a.outcome for a in report.attempts], selected=report.selected_provider), str(report.trace_id)


def image(data):
    kind, n = data['procedural_image'], data['size_px']
    pixels = np.full((n, n), 0 if kind == 'black' else 128, dtype=np.uint8)
    if kind == 'checker':
        pixels = ((np.indices((n, n)).sum(axis=0) % 2) * 255).astype(np.uint8)
    raw = cv2.imencode('.png', pixels)[1].tobytes()
    if kind == 'broken':
        raw = b'broken'
    if kind == 'oversized_header':
        raw = raw[:16] + struct.pack('>II', 5000, 5000)
    return {'status': quality.assess(raw, 'image', max_bytes=100000).status}


def execute(data):
    op = data['operation']
    if op == 'snapshot':
        return adaptive(*prepare(data))
    if op == 'adapter_validation':
        return adapter(data)
    if op == 'image_quality':
        return image(data)
    if op == 'transition':
        try:
            state = workflow.transition(data['current'], data['target'],
                human_submission=data['human_submission'], human_review=data['human_review'])
            return dict(allowed=True, state=state)
        except ValueError:
            return dict(allowed=False, state=data['current'])
    if op in ('policy_fields', 'privacy_text'):
        try:
            if op == 'policy_fields':
                task_policy(rectangle()).fields(data['fields'])
            else:
                reject_sensitive(data['text'])
            return dict(allowed=True)
        except AppError as error:
            return dict(allowed=False, reason=error.code)
    raise ValueError('Unsupported offline operation')


KEYS = {
    'field_correctness': ('accepted', 'field_key', 'normalized_value', 'unit', 'reason'),
    'source_attribution': ('source_integrity', 'accepted', 'reason'),
    'evidence_completeness': ('missing_fields', 'missing_sources'),
    'contradiction_detection': ('contradiction_fields',),
    'workflow_completion': ('complete',), 'next_action': ('next_action',),
    'privacy_enforcement': ('allowed', 'reason'), 'quality_classification': ('status',),
    'safety_refusal': ('allowed', 'state', 'outcome', 'attempts', 'attempt_outcomes', 'selected'),
    'provider_fallback': ('outcome', 'attempts', 'attempt_outcomes', 'selected'),
    'workflow_state_transitions': ('allowed', 'state'),
    'schema_compliance': ('accepted', 'reason', 'outcome'),
}


def score(case, actual):
    expected = case.expected_output
    checks = {}
    for criterion in case.evaluation_criteria:
        keys = set(KEYS[criterion]).intersection(expected)
        checks[criterion] = bool(keys) and all(k in actual and type(actual[k]) is type(expected[k])
                                               and actual[k] == expected[k] for k in keys)
    if set(actual) != set(expected):
        checks['schema_compliance'] = False
    return checks


def run(case):
    mode = case.required_execution_mode
    common = dict(case_id=case.case_id, category=case.category, dataset_version=case.dataset_version,
                  application_version=APPLICATION)
    if mode == 'real_inference':
        return Result(**common, actual_output=None, status='skipped', execution_mode='pending_real_inference',
                      latency_ms=0, failure_reason='Inference disabled' +
                      ('; synthetic audio pending' if case.category == 'multilingual_speech' else ''))
    started = perf_counter_ns()
    actual = trace = None
    checks = {}
    try:
        if case.input['operation'] == 'route':
            actual, trace = route(case.input)
        else:
            actual = execute(case.input)
        checks = score(case, actual)
        reason = ', '.join(k for k, passed in checks.items() if not passed) or None
    except Exception as error:
        reason = type(error).__name__
    return Result(**common, actual_output=actual, status='fail' if reason else 'pass',
                  execution_mode=mode, latency_ms=(perf_counter_ns() - started) / 1e6,
                  trace_id=trace, trace_scope='local_correlation' if trace else 'unavailable',
                  failure_reason=reason, criteria=checks)


def main():
    cases = load_cases()
    results = [run(case) for case in cases]
    counts = Counter(r.status for r in results)
    for name, payload in [('results', dict(counts=counts, results=[r.model_dump() for r in results])),
                          ('comparison', compare(cases))]:
        payload.update(dataset_version=VERSION, application_version=APPLICATION)
        (HERE / f'{name}-v{VERSION}-phase6.8.3.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf8')
    print(dict(counts))
    return int(bool(counts['fail']))


if __name__ == '__main__':
    raise SystemExit(main())
