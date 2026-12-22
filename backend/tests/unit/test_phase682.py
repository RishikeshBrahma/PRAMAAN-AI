"""All traces stay in memory. No hosted operations or live inference."""
import csv
import json
from contextlib import contextmanager
from threading import Event
from time import monotonic

import pytest
from fastapi.testclient import TestClient

from app.ai.observability import FutureAgiSink, Observability, safe_attributes
from evaluation import dossier_scenario
from evaluation.future_agi.runner import HERE, VERSION, load_cases, run, score, compare
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario
from evaluation.workflow_client import WorkflowClient


class Recorder:
    def __init__(self):
        self.rows = []

    @contextmanager
    def span(self, name, attrs, root):
        self.rows.append((name, attrs, root))
        yield self

    def set_attributes(self, attrs):
        assert safe_attributes(attrs) == attrs

    def close(self):
        pass


def test_offline_service_coverage(monkeypatch):
    monkeypatch.setattr('app.main.configure_logging', lambda level: None)
    sink = Recorder()
    app = fixture_app()
    obs = app.state.observability
    obs.sink, obs.status = sink, 'configured'
    with TestClient(app) as client:
        scenario = Scenario(WorkflowClient(client), fixture_settings())
        scenario.resume(scenario.begin())
        saved = dossier_scenario.begin(client, fixture_settings())
        dossier_scenario.finish(client, fixture_settings(), saved)
    assert {name for name, _, _ in sink.rows} >= {
        'workflow.execute', 'workflow.node', 'evidence.ingest', 'privacy.validate',
        'ai.extraction', 'ai.attempt', 'speech.process', 'image.process', 'document.process',
        'observation.extract', 'observation.record', 'observation.confirm', 'evidence.graph', 'evidence.plan', 'dossier.generate', 'expert.review'}
    assert all(safe_attributes(attrs) == attrs for _, attrs, _ in sink.rows)


def test_suppression_and_context_cleanup():
    sink = Recorder()
    obs = Observability(sink, 'configured')
    with obs.local_only(), obs.operation('expert.review'):
        pass
    with pytest.raises(ValueError), obs.operation('workflow.execute'), obs.operation('workflow.execute'):
        with obs.span('workflow.node', {'node': 'load', 'prompt': 'private'}):
            raise ValueError('private')
    with obs.operation('expert.review'):
        pass
    assert [root for _, _, root in sink.rows] == [True, False, True]
    first, child, last = [attrs['correlation_id'] for _, attrs, _ in sink.rows]
    assert first == child != last
    assert 'private' not in str(sink.rows)


def test_shutdown_timeout_and_flush_failure():
    release, done = Event(), Event()
    calls = []

    class Provider:
        def get_tracer(self, name):
            return None

        def force_flush(self, timeout_millis):
            calls.append(timeout_millis)
            release.wait(3)
            raise TimeoutError()

        def shutdown(self):
            done.set()

    obs = Observability(FutureAgiSink(Provider()), 'configured')
    start = monotonic()
    try:
        obs.close(.02)
        obs.close()
        assert monotonic() - start < 1 and not done.is_set()
    finally:
        release.set()
    assert done.wait(2) and calls == [1500]


def test_batch_recovers_and_shutdown_drains():
    sdk = pytest.importorskip('opentelemetry.sdk.trace')
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
    batches = []

    class Offline(SpanExporter):
        def export(self, spans):
            batches.append([s.name for s in spans])
            return SpanExportResult.FAILURE if len(batches) == 1 else SpanExportResult.SUCCESS

    provider = sdk.TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(Offline(), max_queue_size=8, max_export_batch_size=4))
    obs = Observability(FutureAgiSink(provider), 'configured')
    with obs.operation('expert.review'):
        pass
    provider.force_flush(timeout_millis=1000)
    with obs.operation('dossier.generate'):
        pass
    obs.close()
    assert batches == [['expert.review'], ['dossier.generate']]


def test_import_roundtrip_and_execution(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('Unexpected network call')

    # Windows asyncio needs a loopback socket pair to create its event loop.
    monkeypatch.setattr('httpx.AsyncHTTPTransport.handle_async_request', deny)
    monkeypatch.setattr('httpx.HTTPTransport.handle_request', deny)
    cases = load_cases()
    assert len(set(c.case_id for c in cases)) == 50
    with (HERE / f'future-agi-import-v{VERSION}.csv').open(encoding='utf8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    for case, row in zip(cases, rows, strict=True):
        for key in ('input', 'expected_output', 'evaluation_criteria'):
            row[key] = json.loads(row[key])
        assert row == case.model_dump()
        result = run(case)
        if case.required_execution_mode == 'real_inference':
            assert result.status == 'skipped' and result.actual_output is None
        elif case.case_id == 'missing_evidence-04':
            assert result.failure_reason in (None, 'next_action')
            assert result.actual_output['missing_sources'] == ['length']
        else:
            assert result.status == 'pass', case.case_id
            assert not all(score(case, {}).values())
    policies = compare(cases, repeats=2)['policies']
    assert len(policies['adaptive']['cases']) == len(policies['checklist']['cases']) == 12
    assert policies['checklist']['metrics']['false_ready']['count'] == 5
    assert policies['adaptive']['metrics']['false_ready']['count'] == 0
