from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.mock import InMemoryTaskRepository, MOCK_USERS
from app.storage.private import MemoryEvidenceStorage


def test_supabase_auth_maps_verified_subject_to_application_profile():
    settings = Settings(_env_file=None, app_env='test', persistence_mode='postgres', auth_mode='supabase',
                        database_url='postgresql://localhost/test', supabase_url='https://example.test',
                        supabase_publishable_key='test-publishable', supabase_service_role_key='test-service',
                        supabase_jwt_issuer='https://example.test/auth/v1',
                        supabase_jwks_url='https://example.test/auth/v1/.well-known/jwks.json',
                        supabase_storage_bucket='private')
    app = create_app(settings, InMemoryTaskRepository(), MemoryEvidenceStorage())
    private = ec.generate_private_key(ec.SECP256R1())
    app.state.verifier.jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=private.public_key(), algorithm_name='ES256'))
    now = datetime.now(timezone.utc)
    def authorization(subject):
        claims = {'sub': str(subject), 'iss': settings.supabase_jwt_issuer, 'aud': 'authenticated',
                  'role': 'authenticated', 'app_role': 'admin', 'iat': now, 'exp': now + timedelta(minutes=5)}
        token = jwt.encode(claims, private, algorithm='ES256', headers={'kid': 'test'})
        return {'Authorization': f'Bearer {token}'}
    with TestClient(app) as client:
        response = client.get('/api/v1/me', headers=authorization(MOCK_USERS['worker']))
        assert response.status_code == 200 and response.json()['role'] == 'worker'
        assert client.get('/api/v1/me', headers=authorization(uuid4())).status_code == 403
