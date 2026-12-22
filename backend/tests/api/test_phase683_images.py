"""Exercise retained poor uploads, deduplication and retry escalation through HTTP."""
import cv2
import numpy as np

from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID


def test_poor_image_retry_limit(client, headers):
    base = '/api/v1'
    order = client.post(base + '/work-orders', headers=headers('supervisor', 'create-683'),
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    oid = order['id']
    assert client.post(f'{base}/work-orders/{oid}/assign', headers=headers('supervisor', 'assign-683'),
        json={'worker_id': str(MOCK_USERS['worker'])}).status_code == 200
    session = client.post(f'{base}/work-orders/{oid}/start', headers=headers('worker', 'start-683')).json()
    path = f"{base}/sessions/{session['id']}"

    def upload(level, key, actor='worker'):
        image = cv2.imencode('.png', np.full((32, 32), level, dtype=np.uint8))[1].tobytes()
        return client.post(path + '/evidence', headers=headers(actor, key),
            data={'modality': 'image', 'field_keys': 'length'},
            files={'file': ('synthetic.png', image, 'image/png')})

    assert upload(0, 'unauthorized', 'other-worker').status_code == 404
    assert upload(0, 'first').status_code == 202
    assert upload(0, 'duplicate').status_code == 202
    current = client.get(path, headers=headers('worker')).json()
    assert current['status'] == 'needs_evidence'
    assert upload(128, 'second').status_code == 202
    current = client.get(path, headers=headers('worker')).json()
    assert current['status'] == 'escalated'
    assert current['next_action']['type'] == 'escalate'
    assert upload(200, 'after-escalation').status_code == 409

def test_required_image_recovery_through_api(client, headers):
    # Isolated synthetic template variation, matching the original evaluation.
    template = next(t for t in client.app.state.repository._templates if t.id == RECTANGLE_ID)
    template.fields[0]['source_modalities'] = ['image']
    base = '/api/v1'
    order = client.post(base + '/work-orders', headers=headers('supervisor', 'create-source'),
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    oid = order['id']
    client.post(f'{base}/work-orders/{oid}/assign', headers=headers('supervisor', 'assign-source'),
        json={'worker_id': str(MOCK_USERS['worker'])})
    session = client.post(f'{base}/work-orders/{oid}/start', headers=headers('worker', 'start-source')).json()
    path = f"{base}/sessions/{session['id']}"
    evidence = client.post(path + '/text', headers=headers('worker', 'text-source'),
        json={'text': 'Synthetic length is 12 m.', 'field_keys': ['length']}).json()
    context = {'asset_id': 'synthetic', 'measurement_type': 'length', 'period': 'test'}
    body = {'field_key': 'length', 'raw_value': 12, 'unit': 'm', 'context': context,
            'sources': [{'evidence_id': evidence['id'], 'modality': 'text'}]}
    obs = client.post(path + '/observations', headers=headers('worker', 'obs-source'), json=body)
    assert obs.status_code == 201
    confirmed = client.post(path + '/confirmations', headers=headers('worker', 'confirm-source'),
        json={'observation_id': obs.json()['id'], 'expected_revision': obs.json()['revision'], 'decision': 'confirm'})
    assert confirmed.status_code == 200
    assert confirmed.json()['next_action']['type'] == 'ask'
    assert 'image' in confirmed.json()['next_action']['instruction']
    pixels = ((np.indices((32, 32)).sum(axis=0) % 2) * 255).astype(np.uint8)
    image = cv2.imencode('.png', pixels)[1].tobytes()
    uploaded = client.post(path + '/evidence', headers=headers('worker', 'image-source'),
        data={'modality': 'image', 'field_keys': 'length'}, files={'file': ('synthetic.png', image, 'image/png')})
    assert uploaded.status_code == 202
    body['sources'] = [{'evidence_id': uploaded.json()['id'], 'modality': 'image'}]
    obs = client.post(path + '/observations', headers=headers('worker', 'image-observation'), json=body)
    assert obs.status_code == 201
    confirmed = client.post(path + '/confirmations', headers=headers('worker', 'image-confirm'),
        json={'observation_id': obs.json()['id'], 'expected_revision': obs.json()['revision'], 'decision': 'confirm'})
    assert confirmed.status_code == 200
    assert not any(i['code'] == 'source_required' for i in confirmed.json()['issues'])
