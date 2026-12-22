"""Phase 6.8 checks use local exporters only. No hosted telemetry or model calls."""
import asyncio
from contextlib import contextmanager
from statistics import median
import time
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from app.ai.observability import FutureAgiSink, Observability, safe_attributes
from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import ProviderRouter, Registration, RouteRequest
from app.core.config import Settings
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario, SyntheticAdapter


class Output(BaseModel):
    value: int


class Good:
    is_mock = True

    async def execute(self, request, schema):
        from app.ai.providers.router import AdapterResult, TokenUsage
        return AdapterResult({'value': 1}, usage=TokenUsage(12, 3))


class Bad:
    is_mock = True

    async def execute(self, request, schema):
        raise AdapterFailure(status=429, code='insufficient_quota')


def settings(**kwargs):
    return Settings(_env_file=None, app_env='test', **kwargs)


def test_missing_credentials_and_unapproved_destination(monkeypatch):
    assert Observability.from_settings(settings(enable_future_agi=True, fi_api_key=None, fi_secret_key=None)).status == 'unavailable'
    monkeypatch.setenv('FI_TRACES_URL', 'https://unapproved.example')
    config = settings(enable_future_agi=True, fi_api_key=SecretStr('synthetic-key'),
                      fi_secret_key=SecretStr('synthetic-secret'))
    assert Observability.from_settings(config).status == 'unavailable'


def test_sanitization_rejects_payloads_and_unbounded_values():
    correlation = str(uuid4())
    safe = safe_attributes({'trace_id': correlation, 'provider': 'freemodel', 'node': 'speech',
        'prompt': 'synthetic private', 'response': 'synthetic private', 'image': b'private',
        'audio': b'private', 'document': 'private', 'actor': 'private', 'exception': 'private',
        'model_fingerprint': 'sk-private', 'duration_ms': float('nan'), 'input_tokens': -1,
        'reason': 'private@example.test', 'outcome': 'success'})
    assert safe == {'trace_id': correlation, 'provider': 'freemodel', 'node': 'speech', 'outcome': 'success'}


def test_sink_failures_do_not_interrupt_primary_work():
    class Broken:
        def __init__(self, mode):
            self.mode = mode

        @contextmanager
        def span(self, *args):
            if self.mode == 'unavailable':
                raise TimeoutError()
            try:
                yield self
            finally:
                raise RuntimeError('synthetic export failure')

        def set_attributes(self, values):
            raise RuntimeError('synthetic attribute failure')

        def close(self):
            raise RuntimeError('synthetic shutdown failure')

    for mode in ('unavailable', 'export_failure'):
        obs = Observability(Broken(mode), 'configured')
        router = ProviderRouter(settings(), HealthRegistry(MemoryHealthStore()), (
            Registration(Scope('groq', 'synthetic', 'text'), Good(), billing='free'),), obs)
        assert asyncio.run(router.route(RouteRequest(uuid4(), 'text', 'private', consent=True), Output)).value.value == 1
        obs.close()


def test_local_sdk_workflow_and_freemodel_fallback(monkeypatch):
    monkeypatch.setattr('app.main.configure_logging', lambda level: None)
    fi = pytest.importorskip('fi_instrumentation')
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    exporter = InMemorySpanExporter()
    register = fi.register

    def local_register(**kwargs):
        kwargs['batch'] = False
        return register(**kwargs, span_exporter=exporter)

    monkeypatch.setattr(fi, 'register', local_register)
    monkeypatch.delenv('FI_BASE_URL', raising=False)
    monkeypatch.delenv('FI_TRACES_URL', raising=False)
    obs = Observability.from_settings(settings(enable_future_agi=True,
        fi_api_key=SecretStr('synthetic-key'), fi_secret_key=SecretStr('synthetic-secret')))
    assert obs.status == 'configured'
    app = fixture_app()
    app.state.observability.sink = obs.sink
    app.state.observability.status = 'configured'
    router = app.state.provider_router
    router.observability = app.state.observability
    groq = next(r.adapter for r in router.registrations if r.scope.provider == 'groq')
    groq.failure = AdapterFailure(status=429, code='quota_exhausted')
    router.registrations += (Registration(Scope('gemini', 'synthetic-model', 'text'),
                                          SyntheticAdapter('text'), billing='free'),)
    with TestClient(app) as client:
        scenario = Scenario(client, fixture_settings())
        order = scenario.call('POST', '/work-orders', 'supervisor', 'create', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'})
        oid = order['id']
        scenario.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign',
                      json={'worker_id': str(MOCK_USERS['worker'])})
        sid = scenario.call('POST', f'/work-orders/{oid}/start', key='start')['id']
        base = '/sessions/' + sid
        evidence = scenario.call('POST', base + '/text', key='text', expected=202,
                                 json={'text': 'Synthetic private marker: length is 1200 cm.', 'field_keys': ['length']})
        result = scenario.call('POST', base + '/workflow', key='extract', json={
            'kind': 'text', 'options': {'evidence_id': evidence['id'], 'field_keys': ['length'], 'consent': True}})
        assert result['outcome'] == 'candidates'
        interrupted = scenario.call('POST', base + '/workflow', key='pause', json={'kind': 'interrupt'})
        assert interrupted['outcome'] == 'interrupted'
        # FreeModel is exercised only by an injected mock and explicitly synthetic input.
        free_router = ProviderRouter(settings(enable_freemodel=True, llm_text_order='groq,freemodel'),
            HealthRegistry(MemoryHealthStore()), (
                Registration(Scope('groq', 'synthetic', 'text'), Bad(), billing='free'),
                Registration(Scope('freemodel', 'synthetic', 'text'), Good(), billing='free'),
            ), app.state.observability)
        result = asyncio.run(free_router.route(RouteRequest(uuid4(), 'text', 'synthetic private marker',
                                                            consent=True, synthetic=True), Output))
        assert result.scope.provider == 'freemodel' and result.attempts == 2
        report = free_router.observability.recent()[0]
        assert [a.outcome for a in report.attempts] == ['quota_exhausted', 'success']
        spans = exporter.get_finished_spans()
        roots = [s for s in spans if s.name == 'workflow.execute']
        assert len(roots) == 2
        trace = [s for s in spans if s.context.trace_id == roots[0].context.trace_id]
        assert {s.attributes['correlation_id'] for s in trace} == {roots[0].attributes['correlation_id']}
        assert sum(s.parent is None for s in trace) == 1
        assert sum(s.name == 'observation.extract' for s in trace) == 1
        assert {s.name for s in spans} >= {'evidence.ingest', 'privacy.validate'}
        correlation = roots[0].attributes['trace_id']
        assert str(UUID(correlation)) == correlation
        print('Local synthetic workflow correlation ID:', correlation)
        assert roots[1].attributes['outcome'] == 'interrupted'
        assert {'load', 'typed', 'refresh', 'candidates', 'human', 'interrupted'} <= {
            s.attributes['node'] for s in spans if s.name == 'workflow.node'}
        attempts = [s for s in spans if s.name == 'ai.attempt']
        assert any(s.attributes.get('provider') == 'freemodel' and s.attributes.get('output_tokens') == 3 for s in attempts)
        assert any(s.attributes.get('outcome') == 'quota_exhausted' for s in attempts)
        assert any(s.attributes.get('validation') == 'valid' for s in attempts)
        assert all('synthetic private marker' not in str(dict(s.attributes)).lower() and not s.events for s in spans)
        assert any(s.context.trace_id == roots[0].context.trace_id and s.name == 'ai.attempt' for s in spans)


def test_local_workflow_latency_measurement(monkeypatch):
    monkeypatch.setattr('app.main.configure_logging', lambda level: None)
    pytest.importorskip('opentelemetry.sdk.trace')
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    app = fixture_app()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    with TestClient(app) as client:
        scenario = Scenario(client, fixture_settings())
        order = scenario.call('POST', '/work-orders', 'supervisor', 'create', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'})
        oid = order['id']
        scenario.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign',
                      json={'worker_id': str(MOCK_USERS['worker'])})
        sid = scenario.call('POST', f'/work-orders/{oid}/start', key='start')['id']
        obs = app.state.observability
        samples = {'disabled': [], 'local': []}
        for mode in samples:
            if mode == 'local':
                obs.sink, obs.status = FutureAgiSink(provider), 'configured'
            for _ in range(30):
                started = time.perf_counter()
                result = scenario.call('POST', f'/sessions/{sid}/workflow', key='resume', json={'kind': 'resume'})
                samples[mode].append((time.perf_counter() - started) * 1000)
                assert result['outcome'] == 'awaiting_evidence'
        assert exporter.get_finished_spans()
    baseline, traced = (median(samples[key]) for key in ('disabled', 'local'))
    print(f'Local workflow HTTP median, n=30 each: disabled={baseline:.3f}ms, '
          f'in-memory={traced:.3f}ms, delta={traced-baseline:.3f}ms')


@pytest.mark.parametrize('failure', ['invalid_credentials', 'rate_limit', 'timeout', 'unavailable'])
def test_batch_export_failure_is_non_blocking(failure):
    pytest.importorskip('opentelemetry.sdk.trace')
    from threading import Event
    import requests
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    finished = Event()

    class OfflineSession(requests.Session):
        def request(self, *args, **kwargs):
            try:
                if failure == 'timeout':
                    time.sleep(.15)
                    raise requests.exceptions.Timeout('synthetic timeout')
                response = requests.Response()
                response.status_code = {'invalid_credentials': 401, 'rate_limit': 429, 'unavailable': 503}[failure]
                response._content = b''
                response.headers['Retry-After'] = '1'
                return response
            finally:
                finished.set()

    exporter = OTLPSpanExporter(endpoint='https://example.invalid/v1/traces', timeout=.2, session=OfflineSession())
    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=10,
        export_timeout_millis=500, max_queue_size=16, max_export_batch_size=8))
    obs = Observability(FutureAgiSink(provider), 'configured')
    started = time.monotonic()
    with obs.span('workflow.execute', {'outcome': 'success'}, root=True):
        pass
    assert time.monotonic() - started < 1
    assert finished.wait(2)
    obs.close()
