from app.repositories.mock import MOCK_TEMPLATE_ID, MOCK_USERS

BASE = '/api/v1'


def test_private_evidence_authorization_and_retries(client, headers):
    order = client.post(f'{BASE}/work-orders', headers=headers('supervisor', 'create'),
                        json={'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    client.post(f"{BASE}/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
                json={'worker_id': str(MOCK_USERS['worker'])})
    session = client.post(f"{BASE}/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
    path = f"{BASE}/sessions/{session['id']}"
    response = client.post(path + '/text', headers=headers('worker', 'note'), json={'text': 'Synthetic note'})
    assert response.status_code == 202
    evidence = response.json()
    assert evidence['status'] == 'received' and 'text' not in evidence
    assert client.post(path + '/text', headers=headers('worker', 'note'), json={'text': 'Synthetic note'}).json()['id'] == evidence['id']
    assert client.post(path + '/text', headers=headers('worker', 'note'), json={'text': 'Changed'}).status_code == 409
    assert client.post(path + '/text', headers=headers('other-worker', 'bad'), json={'text': 'No access'}).status_code == 404
    assert client.post(path + '/text', headers=headers('supervisor', 'bad'), json={'text': 'No access'}).status_code == 403
    assert client.get(path + '/evidence/' + evidence['id'], headers=headers('supervisor')).status_code == 200
    assert client.get(path + '/evidence/' + evidence['id'], headers=headers('other-worker')).status_code == 404
    uploaded = client.post(path + '/evidence', headers=headers('worker', 'image'),
                           data={'modality': 'image'}, files={'file': ('synthetic.png', b'\x89PNG\r\n\x1a\nsynthetic', 'image/png')})
    assert uploaded.status_code == 202 and uploaded.json()['modality'] == 'image'
    rejected = client.post(path + '/evidence', headers=headers('worker', 'bad-file'),
                           data={'modality': 'image'}, files={'file': ('bad.png', b'not an image', 'image/png')})
    assert rejected.status_code == 415
