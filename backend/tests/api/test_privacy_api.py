from fastapi.testclient import TestClient
from uuid import UUID

from app.ai.providers.health import Scope
from app.ai.providers.router import Registration
from app.main import create_app
from app.privacy import POLICIES
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID
from app.storage.private import evidence_object_key


def setup(client, headers):
    order = client.post('/api/v1/work-orders', headers=headers('supervisor', 'create'),
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    client.post(f"/api/v1/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
                json={'worker_id': str(MOCK_USERS['worker'])})
    session = client.post(f"/api/v1/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
    return '/api/v1/sessions/' + session['id'], session['id']


class NeverCall:
    is_mock = True
    calls = 0

    async def execute(self, request, schema):
        self.calls += 1
        raise AssertionError('Provider must be blocked')


def test_policy_binding_duplicates_and_private_access(settings, headers, caplog):
    app = create_app(settings)
    with TestClient(app) as client:
        path, sid = setup(client, headers)
        marker = 'synthetic@example.invalid'
        denied = client.post(path + '/text', headers=headers('worker', 'bad'), json={'text': marker})
        assert denied.status_code == 422 and marker not in denied.text and marker not in caplog.text
        denied = client.post(path + '/text', headers=headers('worker', 'unknown'),
                             json={'text': 'Length: 12 m', 'field_keys': ['unregistered']})
        assert denied.status_code == 422
        payload = {'text': 'Width: 12 m', 'field_keys': ['width']}
        first = client.post(path + '/text', headers=headers('worker', 'first'), json=payload).json()['id']
        alias = client.post(path + '/text', headers=headers('worker', 'alias'), json=payload).json()['id']
        records = app.state.repository.session_evidence(UUID(sid))
        assert len(records) == 2 and records[0].object_key != records[1].object_key
        assert evidence_object_key(app.state.repository, records[0]) == evidence_object_key(app.state.repository, records[1])
        assert client.get(path + '/evidence/' + first, headers=headers('other-worker')).status_code == 404
        observation = {'field_key': 'length', 'raw_value': 2, 'unit': 'm',
                       'sources': [{'evidence_id': first, 'modality': 'text'}]}
        assert client.post(path + '/observations', headers=headers('worker', 'wrong'), json=observation).status_code == 422
        observation.update(sources=[{'evidence_id': alias, 'modality': 'text'}])
        assert client.post(path + '/observations', headers=headers('worker', 'duplicate'), json=observation).status_code == 409


def test_provider_restriction_keeps_manual_entry_available(settings, headers, monkeypatch):
    adapter = NeverCall()
    monkeypatch.setitem(POLICIES, (RECTANGLE_ID, 1), POLICIES[(RECTANGLE_ID, 1)].model_copy(update={'providers': ()}))
    app = create_app(settings, provider_registrations=(Registration(Scope('groq', 'synthetic', 'text'), adapter, billing='free'),))
    with TestClient(app) as client:
        path, _ = setup(client, headers)
        evidence = client.post(path + '/text', headers=headers('worker', 'note'),
                               json={'text': 'Length: 12 m', 'field_keys': ['length']}).json()['id']
        result = client.post(path + '/text/extract', headers=headers('worker'),
                             json={'evidence_id': evidence, 'field_keys': ['length'], 'consent': True})
        assert result.status_code == 503 and adapter.calls == 0
        manual = client.post(path + '/observations', headers=headers('worker', 'manual'), json={
            'field_key': 'length', 'raw_value': 12, 'unit': 'm',
            'sources': [{'evidence_id': evidence, 'modality': 'text'}]})
        assert manual.status_code == 201


def test_completed_field_requires_explicit_correction(settings, headers):
    with TestClient(create_app(settings)) as client:
        path, _ = setup(client, headers)
        note = {'text': 'Length: 12 m', 'field_keys': ['length']}
        evidence = client.post(path + '/text', headers=headers('worker', 'note'), json=note).json()['id']
        observation = client.post(path + '/observations', headers=headers('worker', 'observation'), json={
            'field_key': 'length', 'raw_value': 12, 'unit': 'm',
            'context': {'asset_id': 'synthetic-box', 'measurement_type': 'length', 'period': 'test'},
            'sources': [{'evidence_id': evidence, 'modality': 'text'}]}).json()
        response = client.post(path + '/confirmations', headers=headers('worker', 'confirm'), json={
            'observation_id': observation['id'], 'expected_revision': observation['revision'], 'decision': 'confirm'})
        assert response.status_code == 200
        assert client.post(path + '/text', headers=headers('worker', 'repeat'), json=note).status_code == 409
        assert client.post(path + '/text', headers=headers('worker', 'invalid-purpose'), json={
            'text': 'Width: 5 m', 'field_keys': ['width'], 'purpose': 'human_correction'}).status_code == 422
        assert client.post(path + '/text', headers=headers('worker', 'correction'), json={
            'text': 'Length: 13 m', 'field_keys': ['length'], 'purpose': 'human_correction'}).status_code == 202
