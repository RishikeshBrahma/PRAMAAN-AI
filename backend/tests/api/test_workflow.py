from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import Scope
from app.ai.providers.router import Registration
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario, SyntheticAdapter


def setup(client):
    s = Scenario(client, fixture_settings())
    order = s.call('POST', '/work-orders', 'supervisor', 'create', expected=201,
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic workflow', 'priority': 'low'})
    oid = order['id']
    s.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign', json={'worker_id': str(MOCK_USERS['worker'])})
    s.call('POST', f'/work-orders/{oid}/reviewer', 'supervisor', 'reviewer', json={'reviewer_id': str(MOCK_USERS['expert'])})
    sid = s.call('POST', f'/work-orders/{oid}/start', key='start')['id']
    return s, '/sessions/' + sid


def test_workflow_record_confirm_conflict_and_escalation(settings, headers):
    app = fixture_app()
    with TestClient(app) as client:
        s, base = setup(client)
        def event(body, key, role='worker', expected=200):
            return s.call('POST', base + '/workflow', role, key, expected=expected, json=body)
        assert event({'kind': 'resume'}, 'resume', 'expert')['outcome'] == 'awaiting_evidence'
        event({'kind': 'resume'}, 'bad', 'other-worker', 404)
        event({'kind': 'escalate', 'expected_revision': 1, 'reason': 'outside_authority'}, 'bad-role', 'expert', 403)
        text = s.call('POST', base + '/text', key='text', expected=202, json={'text': 'Synthetic measurements', 'field_keys': ['length']})
        context = {'asset_id': 'box', 'measurement_type': 'length', 'period': 'test'}
        def record(value, key):
            return event({'kind': 'record', 'observation': {'field_key': 'length', 'raw_value': value,
                'unit': 'm', 'context': context, 'sources': [{'evidence_id': text['id'], 'modality': 'text'}]}}, key)
        first = record(12, 'one')
        assert first['outcome'] == 'awaiting_confirmation'
        assert record(13, 'two')['outcome'] == 'conflict'
        # Unconfirmed alternatives are retained and exposed as a conflict.
        conflict = event({'kind': 'resume'}, 'resume2')
        assert conflict['outcome'] == 'conflict'
        paused = event({'kind': 'interrupt'}, 'pause')
        assert paused['outcome'] == 'interrupted' and paused['error_code'] == 'user_interrupted'
        assert event({'kind': 'resume'}, 'resume-after-pause')['outcome'] == 'conflict'
        obs = first['result']
        latest = max(o['revision'] for o in s.call('GET', base + '/observations'))
        confirmed = event({'kind': 'confirm', 'confirmation': {'observation_id': obs['id'],
            'expected_revision': latest, 'decision': 'confirm'}}, 'confirm')
        assert confirmed['outcome'] == 'awaiting_evidence'
        assert confirmed['session']['next_action']['field_key'] == 'width'
        revision = confirmed['session']['revision']
        body = {'kind': 'escalate', 'expected_revision': revision, 'reason': 'outside_authority'}
        escalated = event(body, 'escalate')
        assert escalated['outcome'] == 'escalated'
        assert event(body, 'escalate') == escalated
        assert event({'kind': 'resume'}, 'resume3', 'expert')['outcome'] == 'escalated'
        assert len(s.call('GET', base + '/observations')) == 3


def test_workflow_provider_fallback_and_failure(settings, headers):
    app = fixture_app()
    router = app.state.provider_router
    groq = next(r.adapter for r in router.registrations if r.scope.capability == 'text')
    groq.failure = AdapterFailure(status=429, code='quota_exhausted')
    fallback = SyntheticAdapter('text')
    router.registrations += (Registration(Scope('gemini', 'synthetic-model', 'text'), fallback, billing='free'),)
    with TestClient(app) as client:
        s, base = setup(client)
        text = s.call('POST', base + '/text', key='text', expected=202, json={'text': 'Synthetic length is 1200 cm.', 'field_keys': ['length']})
        body = {'kind': 'text', 'options': {'evidence_id': text['id'], 'field_keys': ['length'], 'consent': True}}
        result = s.call('POST', base + '/workflow', key='extract', json=body)
        assert result['outcome'] == 'candidates' and groq.calls == fallback.calls == 1
        assert s.call('POST', base + '/workflow', key='extract', json=body) == result
        assert fallback.calls == 1
        fallback.failure = AdapterFailure(status=401)
        failed = s.call('POST', base + '/workflow', key='failure', json=body)
        assert failed['outcome'] == 'interrupted' and failed['error_code'] == 'provider_unavailable'
        assert s.call('GET', base + '/evidence/' + text['id'])['id'] == text['id']
        assert s.call('GET', base + '/observations') == []


def test_workflow_limits_and_concurrent_idempotency():
    app = fixture_app()
    with TestClient(app) as client:
        s, base = setup(client)
        text = s.call('POST', base + '/text', key='text', expected=202, json={'text': 'Synthetic', 'field_keys': ['length']})
        body = {'kind': 'record', 'observation': {'field_key': 'length', 'raw_value': 12, 'unit': 'm',
            'context': {'asset_id': 'box', 'measurement_type': 'length', 'period': 'test'},
            'sources': [{'evidence_id': text['id'], 'modality': 'text'}]}}
        def submit(_):
            return s.call('POST', base + '/workflow', key='same', json=body)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        assert len({r['result']['id'] for r in results}) == 1
        s.call('POST', base + '/workflow', key='same', expected=409, json={'kind': 'escalate',
            'expected_revision': 1, 'reason': 'outside_authority'})
        app.state.workflow_service.recursion_limit = 1
        s.call('POST', base + '/workflow', key='limit', expected=503, json={'kind': 'resume'})
        assert len(s.call('GET', base + '/observations')) == 1


def test_deadline_preserves_committed_result_and_disables_tracing(monkeypatch):
    from langsmith.utils import tracing_is_enabled

    monkeypatch.setenv('LANGSMITH_TRACING', 'true')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'true')
    app = fixture_app()
    service = app.state.workflow_service
    class RecordingSink:
        def __init__(self):
            self.calls = []
        def span(self, *args):
            self.calls.append(args)
            raise RuntimeError('Unexpected hosted export')
        def close(self):
            pass
    sink = RecordingSink()
    with TestClient(app) as client:
        s, base = setup(client)
        service.obs.sink = sink
        text = s.call('POST', base + '/text', key='text', expected=202, json={'text': 'Synthetic', 'field_keys': ['length']})
        body = {'kind': 'record', 'observation': {'field_key': 'length', 'raw_value': 12, 'unit': 'm',
            'context': {'asset_id': 'box', 'measurement_type': 'length', 'period': 'test'},
            'sources': [{'evidence_id': text['id'], 'modality': 'text'}]}}
        original = service.intelligence.record
        def record(*args):
            assert not tracing_is_enabled()
            return original(*args)
        monkeypatch.setattr(service.intelligence, 'record', record)
        ticks = iter([0, 0, 0, 100, 100])
        monkeypatch.setattr(service, 'clock', lambda: next(ticks, 100))
        result = s.call('POST', base + '/workflow', key='deadline', json=body)
        assert result['outcome'] == 'interrupted' and result['error_code'] == 'workflow_deadline'
        assert result['result']['id']
        assert s.call('POST', base + '/workflow', key='deadline', json=body) == result
        assert len(s.call('GET', base + '/observations')) == 1
        assert sink.calls == []
        ticks = iter([0, 100])
        monkeypatch.setattr(service, 'clock', lambda: next(ticks, 100))
        s.call('POST', base + '/workflow', key='expired-before-start', expected=503, json=body)
        assert len(s.call('GET', base + '/observations')) == 1
