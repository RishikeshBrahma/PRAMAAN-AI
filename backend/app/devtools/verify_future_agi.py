"""One-shot synthetic Future AGI smoke test. Never retry an export automatically."""
import argparse
import json
import logging
from pathlib import Path
from threading import Lock
import time
from unittest.mock import patch
from uuid import UUID

import requests
from requests.adapters import HTTPAdapter

from app.ai.observability import FutureAgiSink, Observability, safe_attributes
from app.core.config import ROOT, Settings

BASE = 'https://api.futureagi.com'
RECEIPT = ROOT / 'tmp' / 'phase681-export-attempt.json'
MARKER = 'Synthetic private marker: length 1200 cm.'


def run():
    from fastapi.testclient import TestClient
    import fi_instrumentation
    from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
    from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceResponse
    from evaluation.multimodal_readiness import fixture_app, fixture_settings
    from evaluation.multimodal_scenario import Scenario, SyntheticAdapter
    from app.ai.providers.failures import AdapterFailure
    from app.ai.providers.health import Scope
    from app.ai.providers.router import Registration
    from app.repositories.mock import MOCK_USERS
    from app.task_packs.simulated.rectangle import RECTANGLE_ID

    if RECEIPT.exists():
        raise ValueError('An export was already attempted. Automatic rerun is prohibited.')
    settings = Settings(ai_mode='mock', enable_live_llm=False, enable_live_speech=False,
        enable_live_vision=False, enable_paid_llm=False, enable_freemodel=False,
        enable_future_agi=True, persistence_mode='memory', auth_mode='mock', app_env='test')
    if not settings.fi_api_key or not settings.fi_secret_key:
        raise ValueError('Missing Future AGI credentials.')
    keys = [settings.fi_api_key.get_secret_value(), settings.fi_secret_key.get_secret_value()]
    if not all(keys):
        raise ValueError('Missing Future AGI credentials.')

    class Collector(SpanExporter):
        def __init__(self):
            self.spans, self.overflow, self.lock = [], False, Lock()

        def export(self, spans):
            with self.lock:
                if len(self.spans) + len(spans) > 50:
                    self.overflow = True
                    return SpanExportResult.FAILURE
                self.spans.extend(spans)
            return SpanExportResult.SUCCESS

        def shutdown(self):
            pass

    collector = Collector()
    register = fi_instrumentation.register

    def register_local(**kwargs):
        # Use the existing SDK registration, with an in-memory collector.
        kwargs.update(batch=False, span_exporter=collector)
        for key in ('max_queue_size', 'max_export_batch_size', 'export_timeout_millis'):
            kwargs.pop(key, None)
        return register(**kwargs)

    app = fixture_app()
    obs = app.state.observability
    receipt = {'export_attempted': False, 'ingestion': 'not_attempted'}
    try:
        with TestClient(app) as client:
            scenario = Scenario(client, fixture_settings())
            order = scenario.call('POST', '/work-orders', 'supervisor', 'create', expected=201,
                json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'})
            oid = order['id']
            scenario.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign',
                json={'worker_id': str(MOCK_USERS['worker'])})
            sid = scenario.call('POST', f'/work-orders/{oid}/start', key='start')['id']
            base = '/sessions/' + sid
            evidence = scenario.call('POST', base + '/text', key='text', expected=202, json={'text': MARKER})
            router = app.state.provider_router
            groq = next(r.adapter for r in router.registrations if r.scope.provider == 'groq')
            groq.failure = AdapterFailure(status=429, code='quota_exhausted')
            router.registrations += (Registration(Scope('gemini', 'synthetic-model', 'text'),
                SyntheticAdapter('text'), billing='free'),)
            with patch.object(fi_instrumentation, 'register', register_local):
                sink = FutureAgiSink.create(settings)
            obs.sink, obs.status = sink, 'configured'
            result = scenario.call('POST', base + '/workflow', key='extract', json={
                'kind': 'text', 'options': {'evidence_id': evidence['id'], 'field_keys': ['length'], 'consent': True}})
            if result['outcome'] != 'candidates':
                raise ValueError('Synthetic workflow did not complete as expected.')
    finally:
        obs.close()
        obs.sink, obs.status = None, 'disabled'

    spans = collector.spans
    roots = [span for span in spans if span.name == 'workflow.execute']
    names = {span.name for span in spans}
    if collector.overflow or len(roots) != 1 or not 0 < len(spans) <= 50:
        raise ValueError('Trace volume or root count exceeded the limit.')
    if not {'workflow.node', 'ai.extraction', 'ai.attempt'} <= names:
        raise ValueError('Required synthetic spans are missing.')
    trace_id = roots[0].context.trace_id
    for span in spans:
        if (span.context.trace_id != trace_id or dict(span.attributes) != safe_attributes(dict(span.attributes))
                or span.events or span.links or span.status.description):
            raise ValueError('Span sanitization check failed.')
    body = encode_spans(spans).SerializeToString()
    if any(value.encode() in body for value in [MARKER, *keys]):
        raise ValueError('Payload sanitization check failed.')
    receipt.update(trace_id=f'{trace_id:032x}', correlation_id=roots[0].attributes['trace_id'],
                   span_count=len(spans), payload_bytes=len(body), sanitization='passed')
    headers = {'X-Api-Key': keys[0], 'X-Secret-Key': keys[1]}
    RECEIPT.parent.mkdir(exist_ok=True)
    # Create the marker before sending, even if the network result is ambiguous.
    receipt.update(export_attempted=True, ingestion='unconfirmed')
    with RECEIPT.open('x', encoding='utf-8') as file:
        json.dump(receipt, file, indent=2)
    with requests.Session() as session:
        session.trust_env = False
        session.mount('https://', HTTPAdapter(max_retries=0))
        started = time.perf_counter()
        try:
            response = session.post(BASE + '/tracer/v1/traces', data=body,
                headers={**headers, 'Content-Type': 'application/x-protobuf'}, timeout=8, allow_redirects=False)
            receipt['http_status'] = response.status_code
            if response.status_code == 200:
                reply = ExportTraceServiceResponse.FromString(response.content)
                receipt['rejected_spans'] = reply.partial_success.rejected_spans
                receipt['ingestion'] = 'accepted' if not reply.partial_success.rejected_spans else 'partial'
        except (requests.RequestException, ValueError):
            receipt['ingestion'] = 'unconfirmed'
        finally:
            receipt['export_latency_ms'] = round((time.perf_counter() - started) * 1000, 2)
    RECEIPT.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    return receipt


def verify_existing():
    """Read an existing receipt. This path cannot send spans."""
    receipt = json.loads(RECEIPT.read_text(encoding='utf-8'))
    if receipt.get('ingestion') not in ('accepted', 'remotely_verified'):
        raise ValueError('An accepted export is required.')
    settings = Settings(enable_future_agi=False, ai_mode='mock', enable_live_llm=False,
        enable_live_speech=False, enable_live_vision=False, enable_paid_llm=False, enable_freemodel=False)
    if not settings.fi_api_key or not settings.fi_secret_key:
        raise ValueError('Missing credentials.')
    headers = {'X-Api-Key': settings.fi_api_key.get_secret_value(),
               'X-Secret-Key': settings.fi_secret_key.get_secret_value()}
    trace_uuid = UUID(hex=receipt['trace_id'])

    def same_trace(value):
        try:
            return isinstance(value, str) and UUID(value) == trace_uuid
        except ValueError:
            return False

    with requests.Session() as session:
        session.trust_env = False
        session.mount('https://', HTTPAdapter(max_retries=0))
        projects = session.get(BASE + '/tracer/project/list_projects/', headers=headers,
            params={'name': 'pramaan-ai', 'project_type': 'observe', 'page_size': 100},
            timeout=8, allow_redirects=False)
        if projects.status_code != 200:
            raise ValueError('Project lookup failed.')
        matches = [p for p in projects.json()['result']['table'] if p.get('name') == 'pramaan-ai']
        if len(matches) != 1:
            raise ValueError('Project is ambiguous or missing.')
        project_id = str(UUID(matches[0]['id']))
        spans = session.get(BASE + '/tracer/observation-span/list_spans_observe/', headers=headers,
            params={'project_id': project_id, 'page_size': 50}, timeout=8, allow_redirects=False)
        receipt['span_list_status'] = spans.status_code
        if spans.status_code == 200:
            rows = spans.json()['result']['table']
            matched = [row for row in rows if same_trace(row.get('trace_id'))]
            allowed_names = {'workflow.execute', 'workflow.node', 'ai.extraction', 'ai.attempt',
                'intelligence.evaluate', 'image.quality', 'image.ocr', 'vision.extract', 'document.extract'}
            names = sorted({row.get('span_name') for row in matched if row.get('span_name') in allowed_names})
            receipt['matched_remote_spans'] = len(matched)
            receipt['remote_span_names'] = names
            receipt['project_id'] = project_id
            if len(matched) == receipt['span_count'] and {'workflow.execute', 'workflow.node',
                    'ai.extraction', 'ai.attempt'} <= set(names):
                receipt['ingestion'] = 'remotely_verified'
    RECEIPT.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    return receipt


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--confirm-free-workspace', action='store_true')
    mode.add_argument('--verify-existing', action='store_true')
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        print(json.dumps(verify_existing() if args.verify_existing else run(), indent=2))
    except Exception:
        # Exceptions may contain credentials or request data.
        print('Verification stopped. Inspect the local attempt receipt if present. No automatic retry.')
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
