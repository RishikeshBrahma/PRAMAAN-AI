from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt

from app.repositories.mock import MOCK_TEMPLATE_ID, MOCK_USERS

BASE = '/api/v1'


def test_health_readiness_and_cors(client):
    assert client.get(f'{BASE}/health').json() == {'status': 'ok', 'mode': 'mock'}
    assert client.get(f'{BASE}/ready').json() == {'status': 'ready', 'mode': 'mock'}
    allowed = client.options(f'{BASE}/me', headers={'Origin': 'http://localhost:3000', 'Access-Control-Request-Method': 'GET'})
    assert allowed.headers['access-control-allow-origin'] == 'http://localhost:3000'
    denied = client.options(f'{BASE}/me', headers={'Origin': 'https://untrusted.example', 'Access-Control-Request-Method': 'GET'})
    assert 'access-control-allow-origin' not in denied.headers


def test_auth_errors_and_validation_are_sanitized(client, headers):
    response = client.get(f'{BASE}/me')
    assert response.status_code == 401
    assert response.headers['www-authenticate'] == 'Bearer'
    assert response.json()['request_id'] == response.headers['x-request-id']
    assert client.get(f'{BASE}/me', headers={'Authorization': 'Bearer invalid'}).status_code == 401
    assert client.get(f'{BASE}/me', headers=headers('worker')).json()['role'] == 'worker'
    response = client.post(f'{BASE}/work-orders', headers=headers('supervisor', 'bad'),
                           json={'template_id': 'secret-invalid-input', 'site': 'Site', 'priority': 'low'})
    assert response.status_code == 422
    assert response.json()['code'] == 'validation_error'
    assert 'secret-invalid-input' not in response.text
    assert client.get('/missing').json()['code'] == 'http_error'


def test_assignment_and_session_flow(client, headers):
    templates = client.get(f'{BASE}/templates', headers=headers('supervisor'))
    assert templates.status_code == 200 and templates.json()[0]['simulated'] is True
    body = {'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Synthetic site', 'priority': 'medium'}
    created = client.post(f'{BASE}/work-orders', headers=headers('supervisor', 'create'), json=body)
    assert created.status_code == 201
    order_id = created.json()['id']
    assert client.post(f'{BASE}/work-orders', headers=headers('supervisor', 'create'), json=body).json()['id'] == order_id
    assert client.post(f'{BASE}/work-orders', headers=headers('supervisor', 'create'), json={**body, 'site': 'Changed'}).status_code == 409
    assert client.post(f'{BASE}/work-orders', headers=headers('worker', 'no'), json=body).status_code == 403
    assigned = client.post(f'{BASE}/work-orders/{order_id}/assign', headers=headers('supervisor', 'assign'),
                           json={'worker_id': str(MOCK_USERS['worker'])})
    assert assigned.status_code == 200 and assigned.json()['status'] == 'assigned'
    assert len(client.get(f'{BASE}/work-orders/my', headers=headers('worker')).json()) == 1
    assert client.get(f'{BASE}/work-orders/my', headers=headers('other-worker')).json() == []
    assert client.get(f'{BASE}/work-orders', headers=headers('other-supervisor')).json() == []
    assert client.post(f'{BASE}/work-orders/{order_id}/start', headers=headers('other-worker', 'start')).status_code == 404
    started = client.post(f'{BASE}/work-orders/{order_id}/start', headers=headers('worker', 'start'))
    assert started.status_code == 200
    session_id = started.json()['id']
    assert client.post(f'{BASE}/work-orders/{order_id}/start', headers=headers('worker', 'retry')).json()['id'] == session_id
    assert client.get(f'{BASE}/sessions/{session_id}', headers=headers('supervisor')).status_code == 200
    assert client.get(f'{BASE}/sessions/{session_id}', headers=headers('other-worker')).status_code == 404
    assert client.post(f'{BASE}/work-orders/{order_id}/assign', headers=headers('supervisor', 'late'),
                       json={'worker_id': str(MOCK_USERS['other-worker'])}).status_code == 409


def test_idempotency_header_and_uuid_validation(client, headers):
    response = client.post(f'{BASE}/work-orders', headers=headers('supervisor'),
                           json={'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Site', 'priority': 'low'})
    assert response.status_code == 422
    assert client.get(f'{BASE}/sessions/not-a-uuid', headers=headers('worker')).status_code == 422
    assert client.get(f'{BASE}/sessions/{UUID(int=999)}', headers=headers('worker')).status_code == 404


def test_token_claims_cannot_override_repository_role(client, settings, test_signing_secret):
    now = datetime.now(timezone.utc)
    claims = {'sub': str(MOCK_USERS['worker']), 'iss': settings.mock_jwt_issuer,
              'aud': settings.mock_jwt_audience, 'iat': now, 'exp': now + timedelta(minutes=5),
              'token_use': 'local_mock', 'role': 'admin'}
    token = jwt.encode(claims, test_signing_secret, algorithm='HS256')
    assert client.get(f'{BASE}/me', headers={'Authorization': f'Bearer {token}'}).json()['role'] == 'worker'
    expired = jwt.encode({**claims, 'exp': now - timedelta(seconds=1)}, test_signing_secret, algorithm='HS256')
    assert client.get(f'{BASE}/me', headers={'Authorization': f'Bearer {expired}'}).status_code == 401
    wrong_issuer = jwt.encode({**claims, 'iss': 'untrusted'}, test_signing_secret, algorithm='HS256')
    assert client.get(f'{BASE}/me', headers={'Authorization': f'Bearer {wrong_issuer}'}).status_code == 401
