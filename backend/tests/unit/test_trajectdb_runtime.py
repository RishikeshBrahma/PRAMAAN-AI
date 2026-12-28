from threading import Lock
import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.ai.observability import Observability, _failure_metadata
from app.ai.trajectdb_runtime import TrajectDBTraceStore, TraceStoreUnavailable
from app.core.config import Settings
from app.ai.providers.router import ProviderUnavailable
from app.orchestration.graph import _trace_state_metadata
from app.schemas.tasks import Session
from app.task_packs.simulated.rectangle import RECTANGLE_ID
from app.repositories.mock import MOCK_USERS
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario


class EmbeddedMemory:
    def __init__(self):
        self.rows = []
        self.lock = Lock()
        self.closed = False

    def ingest_span(self, span):
        with self.lock:
            self.rows.append(dict(span))
        return {'ingested': 1}

    def query(self, sql):
        trace_id = sql.split("WHERE trace_id = '", 1)[1].split("'", 1)[0]
        with self.lock:
            matches = [row for row in self.rows if row['trace_id'] == trace_id]
        return {'rows': [{key: row.get(key) for key in
                ('trace_id', 'span_id', 'parent_span_id', 'name', 'start_ns', 'duration_ms', 'attributes')}
                for row in matches]}

    def close(self):
        self.closed = True


def test_local_spans_are_session_scoped_nested_and_admin_read_only():
    app = fixture_app()
    store = TrajectDBTraceStore(EmbeddedMemory(), enabled=True)
    app.state.trajectdb_trace_store = store
    app.state.observability.trajectory_store = store
    with TestClient(app) as client:
        scenario = Scenario(client, fixture_settings())
        order = scenario.call('POST', '/work-orders', 'supervisor', 'create', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic trace site', 'priority': 'low'})
        scenario.call('POST', f"/work-orders/{order['id']}/assign", 'supervisor', 'assign',
            json={'worker_id': str(MOCK_USERS['worker'])})
        session_id = UUID(scenario.call('POST', f"/work-orders/{order['id']}/start", key='start')['id'])
        evidence = scenario.call('POST', f'/sessions/{session_id}/text', key='text', expected=202,
            json={'text': 'Synthetic measurement', 'field_keys': ['length']})
        scenario.call('POST', f'/sessions/{session_id}/workflow', key='record', json={
            'kind': 'record', 'observation': {'field_key': 'length', 'raw_value': 12, 'unit': 'm',
                'context': {'asset_id': 'fixture', 'measurement_type': 'length', 'period': 'synthetic'},
                'sources': [{'evidence_id': evidence['id'], 'modality': 'text'}]}})

        scenario.call('GET', f'/sessions/{session_id}/trace', 'worker', expected=403)
        data = scenario.call('GET', f'/sessions/{session_id}/trace', 'admin')
        assert data['trace_id'] == str(session_id)
        assert {'workflow.execute', 'workflow.node', 'intelligence.evaluate', 'validation.rule'} <= {
            span['name'] for span in data['spans']}
        root = next(span for span in data['spans'] if span['name'] == 'workflow.execute')
        child = next(span for span in data['spans'] if span['parent_span_id'] == root['span_id'])
        assert root['started_at'] and root['ended_at'] and root['duration_ms'] >= 0
        assert 'Synthetic trace site' not in str(data)
        assert all('attributes' not in span for span in data['spans'])


def test_successful_processing_with_contradiction_is_not_traced_as_success():
    session = Session(id=uuid4(), order_id=uuid4(), status='collecting', revision=3,
        completed=1, required=2, issues=[{'code': 'contradiction', 'field_key': 'width'}])
    store = TrajectDBTraceStore(EmbeddedMemory(), enabled=True)
    obs = Observability(trajectory_store=store)
    with obs.session_trace(session.id), obs.span('workflow.execute', {'trace_id': str(session.id)}, root=True) as annotate:
        with obs.span('ai.attempt', {'provider': 'groq', 'model_fingerprint': 'a1b2c3d4e5f6'}) as provider_span:
            provider_span({'outcome': 'success', 'validation': 'valid'})
        # A provider response can be valid while authoritative deterministic state has a contradiction.
        metadata = _trace_state_metadata(session)
        annotate(metadata)
    rows = store.query(session.id)
    by_name = {row['name']: TrajectDBTraceStore.public_span(row) for row in rows}
    assert by_name['ai.attempt']['outcome'] == 'success'
    assert by_name['workflow.execute']['outcome'] == 'contradiction'
    assert by_name['workflow.execute']['code'] == 'contradiction'
    obs.close()


def test_safe_expert_escalation_is_needs_review_not_failure():
    session = Session(id=uuid4(), order_id=uuid4(), status='escalated', revision=2,
        completed=0, required=2, issues=[{'code': 'outside_authority', 'field_key': 'workflow'}])
    metadata = _trace_state_metadata(session)
    assert metadata == {'outcome': 'needs_review', 'reason': 'safe_escalation', 'code': 'outside_authority'}


def test_trace_outcome_taxonomy_keeps_failure_and_review_states_distinct():
    missing = Session(id=uuid4(), order_id=uuid4(), status='collecting', revision=1,
        completed=0, required=1, next_action={'type': 'ask', 'instruction': 'Synthetic request.',
            'field_key': 'width', 'reason': 'missing'},
        issues=[])
    invalid = Session(id=uuid4(), order_id=uuid4(), status='collecting', revision=2,
        completed=1, required=1, issues=[{'code': 'rule_fail', 'field_key': 'length'}])
    outcomes = {
        _failure_metadata(ProviderUnavailable())['outcome'],
        _failure_metadata(TimeoutError())['outcome'],
        _trace_state_metadata(invalid)['outcome'],
        _trace_state_metadata(missing)['outcome'],
        _trace_state_metadata(Session(id=uuid4(), order_id=uuid4(), status='collecting', revision=1,
            completed=0, required=1, issues=[{'code': 'contradiction', 'field_key': 'width'}]))['outcome'],
        _trace_state_metadata(Session(id=uuid4(), order_id=uuid4(), status='escalated', revision=2,
            completed=0, required=1, issues=[{'code': 'outside_authority', 'field_key': 'workflow'}]))['outcome'],
    }
    assert outcomes == {'provider_error', 'timeout', 'validation_failure', 'missing_evidence',
                        'contradiction', 'needs_review'}


def test_trajectdb_unavailability_never_interrupts_workflow_span():
    class BrokenEmbedded(EmbeddedMemory):
        def ingest_span(self, span):
            raise OSError('private native storage detail')

    store = TrajectDBTraceStore(BrokenEmbedded(), enabled=True)
    obs = Observability(trajectory_store=store)
    session_id = uuid4()
    with obs.session_trace(session_id), obs.span('workflow.execute', {'trace_id': str(session_id)}, root=True) as annotate:
        annotate({'outcome': 'success'})
    # A flush/query observes the failure, while the operation above completed normally.
    with pytest.raises(TraceStoreUnavailable):
        store.query(session_id)
    obs.close()


def test_tracing_is_disabled_by_default_and_restricted_to_development(monkeypatch):
    monkeypatch.delenv('ENABLE_TRAJECTDB_TRACING', raising=False)
    monkeypatch.delenv('APP_ENV', raising=False)
    assert Settings(_env_file=None).enable_trajectdb_tracing is False
    with pytest.raises(ValueError, match='restricted to local and test'):
        Settings(_env_file=None, app_env='production', enable_trajectdb_tracing=True)


def test_existing_native_embedded_sdk_roundtrip_when_opted_in():
    if os.getenv('PRAMAAN_TEST_TRAJECTDB_NATIVE') != '1':
        pytest.skip('Native TrajectDB opt-in required')
    settings = Settings(_env_file=None, app_env='test', enable_trajectdb_tracing=True,
        trajectdb_path=':memory:', trajectdb_lib_path=os.getenv('TRAJECTDB_LIB_PATH', ''))
    store = TrajectDBTraceStore.from_settings(settings)
    assert store.available
    app = fixture_app()
    app.state.trajectdb_trace_store = store
    app.state.observability.trajectory_store = store
    with TestClient(app) as client:
        scenario = Scenario(client, fixture_settings())
        order = scenario.call('POST', '/work-orders', 'supervisor', 'native-create', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic native trace', 'priority': 'low'})
        scenario.call('POST', f"/work-orders/{order['id']}/assign", 'supervisor', 'native-assign',
            json={'worker_id': str(MOCK_USERS['worker'])})
        session_id = UUID(scenario.call('POST', f"/work-orders/{order['id']}/start", key='native-start')['id'])
        evidence = scenario.call('POST', f'/sessions/{session_id}/text', key='native-text', expected=202,
            json={'text': 'Synthetic measurement', 'field_keys': ['length']})
        scenario.call('POST', f'/sessions/{session_id}/workflow', key='native-record', json={
            'kind': 'record', 'observation': {'field_key': 'length', 'raw_value': 12, 'unit': 'm',
                'context': {'asset_id': 'fixture', 'measurement_type': 'length', 'period': 'synthetic'},
                'sources': [{'evidence_id': evidence['id'], 'modality': 'text'}]}})
        data = scenario.call('GET', f'/sessions/{session_id}/trace', 'admin')
        assert data['trace_id'] == str(session_id)
        assert {'workflow.execute', 'validation.rule'} <= {span['name'] for span in data['spans']}

