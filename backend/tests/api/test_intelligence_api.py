from uuid import UUID

from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID


def test_synthetic_evaluation_correction_and_access(client, headers):
    base = '/api/v1'
    order = client.post(base + '/work-orders', headers=headers('supervisor', 'order'),
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic geometry', 'priority': 'low'})
    assert order.status_code == 201
    oid = order.json()['id']
    assert client.post(f'{base}/work-orders/{oid}/assign', headers=headers('supervisor', 'assign'),
        json={'worker_id': str(MOCK_USERS['worker'])}).status_code == 200
    session = client.post(f'{base}/work-orders/{oid}/start', headers=headers('worker', 'start')).json()
    path = f"{base}/sessions/{session['id']}"
    initial = client.app.state.repository._snapshots[(UUID(session['id']), session['revision'])]
    assert initial.planning.selected_id == 'ask_length'
    assert client.get(path + '/observations', headers=headers('other-worker')).status_code == 404
    early = client.post(path + '/text', headers=headers('worker', 'early'), json={'text': 'Synthetic width', 'field_keys': ['width']})
    assert client.post(path + '/observations', headers=headers('worker', 'early-observation'),
        json={'field_key': 'width', 'raw_value': 15, 'unit': 'm',
              'sources': [{'evidence_id': early.json()['id'], 'modality': 'text'}]}).status_code == 409

    def candidate(field, value, unit, key):
        e = client.post(path + '/text', headers=headers('worker', 'e-' + key),
                        json={'text': f'Synthetic {field}: {value} {unit}', 'field_keys': [field],
                              'purpose': 'human_correction' if key == 'conflict' else 'task_evidence'})
        assert e.status_code == 202
        data = {'field_key': field, 'raw_value': value, 'unit': unit,
                'context': {'asset_id': 'synthetic-box', 'measurement_type': field, 'period': 'test'},
                'sources': [{'evidence_id': e.json()['id'], 'modality': 'text', 'locator': 'manual entry'}]}
        response = client.post(path + '/observations', headers=headers('worker', 'o-' + key), json=data)
        assert response.status_code == 201, response.text
        assert client.post(path + '/observations', headers=headers('worker', 'o-' + key), json=data).json()['id'] == response.json()['id']
        return response.json()

    def confirm(obs, revision, key, **extra):
        return client.post(path + '/confirmations', headers=headers('worker', key),
            json={'observation_id': obs['id'], 'expected_revision': revision, 'decision': 'confirm', **extra})

    length = candidate('length', 2000, 'cm', 'length')
    assert length['normalized_value'] == 20
    assert confirm(length, 1, 'confirm-length').status_code == 200
    width = candidate('width', 15, 'm', 'width')
    ready = confirm(width, 1, 'confirm-width')
    assert ready.status_code == 200 and ready.json()['status'] == 'ready_for_review'
    assert ready.json()['completed'] == 2
    conflict = candidate('length', 18, 'm', 'conflict')
    state = client.get(path, headers=headers('worker')).json()
    assert state['status'] == 'needs_evidence'
    assert any(i['code'] == 'contradiction' for i in state['issues'])
    assert confirm(conflict, 1, 'stale').status_code == 409
    assert client.post(path + '/confirmations', headers=headers('other-worker', 'denied'),
        json={'observation_id': conflict['id'], 'expected_revision': 3, 'decision': 'confirm'}).status_code == 404
    resolved = confirm(conflict, 3, 'resolve')
    assert resolved.status_code == 200 and resolved.json()['status'] == 'ready_for_review'
    assert confirm(conflict, 3, 'resolve').json()['revision'] == resolved.json()['revision']
    assert client.get(path + '/next-action', headers=headers('worker')).json() is None
    observations = client.get(path + '/observations', headers=headers('supervisor')).json()
    assert len(observations) == 6
    graph = client.get(path + '/evidence-graph', headers=headers('worker')).json()
    assert any(e['kind'] == 'superseded_by' for e in graph['edges'])
    assert any(n['kind'] == 'rule' and n['outcome'] == 'pass' for n in graph['nodes'])
    snapshot = client.app.state.repository._snapshots[(UUID(session['id']), resolved.json()['revision'])]
    assert snapshot.rules[0].value == 270
    assert client.get(path + '/evidence-graph', headers=headers('other-supervisor')).status_code == 404
    correction = {'observation_id': conflict['id'], 'expected_revision': 4,
                  'decision': 'correct', 'corrected_value': 19, 'reason': 'Synthetic transcription correction'}
    corrected = client.post(path + '/confirmations', headers=headers('worker', 'correct'), json=correction)
    assert corrected.status_code == 200
    snapshot = client.app.state.repository._snapshots[(UUID(session['id']), corrected.json()['revision'])]
    assert snapshot.rules[0].value == 285


def test_observation_rejects_foreign_evidence_and_unknown_fields(client, headers):
    from app.repositories.mock import MOCK_TEMPLATE_ID
    base = '/api/v1'
    order = client.post(base + '/work-orders', headers=headers('supervisor', 'order'),
        json={'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    client.post(f"{base}/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
        json={'worker_id': str(MOCK_USERS['worker'])})
    session = client.post(f"{base}/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
    path = f"{base}/sessions/{session['id']}/observations"
    body = {'field_key': 'sample_note', 'raw_value': 'test',
            'sources': [{'evidence_id': '00000000-0000-0000-0000-000000000099', 'modality': 'text'}]}
    assert client.post(path, headers=headers('worker', 'foreign'), json=body).status_code == 422
    assert client.post(path, headers=headers('worker', 'unknown'), json={**body, 'field_key': 'unknown'}).status_code == 422
    response = client.post(path, headers=headers('worker', 'extra'), json={**body, 'synthetic-secret-marker': 'value'})
    assert response.status_code == 422 and 'synthetic-secret-marker' not in response.text
    assert client.get(path, headers=headers('worker')).json() == []
