from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.errors import AppError
from app.core.security import SupabaseVerifier


def test_supabase_verifier_checks_signature_claims_and_algorithm():
    private = ec.generate_private_key(ec.SECP256R1())
    verifier = SupabaseVerifier('https://example.test/auth/v1', 'authenticated', 'https://example.test/jwks')
    verifier.jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=private.public_key(), algorithm_name='ES256'))
    now = datetime.now(timezone.utc)
    user = uuid4()
    claims = {'sub': str(user), 'iss': verifier.issuer, 'aud': 'authenticated', 'role': 'authenticated',
              'iat': now, 'exp': now + timedelta(minutes=5)}
    def token(values):
        return jwt.encode(values, private, algorithm='ES256', headers={'kid': 'test'})
    assert verifier.subject(token(claims)) == user
    assert verifier.subject(token({**claims, 'iat': now + timedelta(seconds=15)})) == user
    for changes in [{'aud': 'other'}, {'iss': 'https://other.test'}, {'role': 'service_role'},
                    {'exp': now - timedelta(seconds=1)}, {'sub': 'invalid'},
                    {'iat': now + timedelta(seconds=60)}, {'iat': 'invalid'}]:
        with pytest.raises(AppError) as error:
            verifier.subject(token({**claims, **changes}))
        assert error.value.status == 401
    with pytest.raises(AppError):
        verifier.subject(jwt.encode(claims, 'untrusted-secret-at-least-32-characters', algorithm='HS256', headers={'kid': 'test'}))
