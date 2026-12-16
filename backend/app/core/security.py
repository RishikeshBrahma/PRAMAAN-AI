from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError

from app.core.errors import AppError
from app.schemas.tasks import Profile

bearer = HTTPBearer(auto_error=False, scheme_name='bearerAuth', bearerFormat='JWT')


class SupabaseVerifier:
    def __init__(self, issuer: str, audience: str, jwks_url: str):
        self.issuer = issuer.rstrip('/')
        self.audience = audience
        self.jwks = jwt.PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=300, timeout=5)

    def ready(self) -> bool:
        try:
            return any(key.algorithm_name in {'ES256', 'RS256'} for key in self.jwks.get_signing_keys())
        except PyJWKClientError:
            return False

    def subject(self, token: str) -> UUID:
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get('alg')
            if algorithm not in {'ES256', 'RS256'} or not header.get('kid'):
                raise jwt.InvalidTokenError('Unsupported signing key')
            key = self.jwks.get_signing_key_from_jwt(token)
            if key.algorithm_name != algorithm:
                raise jwt.InvalidTokenError('Signing algorithm mismatch')
            claims = jwt.decode(token, key.key, algorithms=[algorithm], issuer=self.issuer, audience=self.audience,
                                options={'require': ['sub', 'iss', 'aud', 'iat', 'exp', 'role']})
            if claims['role'] != 'authenticated':
                raise jwt.InvalidTokenError('Not a user access token')
            return UUID(claims['sub'])
        except PyJWKClientConnectionError:
            raise AppError(503, 'auth_unavailable', 'Authentication service is unavailable.') from None
        except (jwt.InvalidTokenError, PyJWKClientError, ValueError, TypeError, KeyError):
            raise AppError(401, 'unauthorized', 'A valid bearer token is required.') from None


def issue_mock_token(user_id: UUID, secret: str, issuer: str, audience: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub': str(user_id), 'iss': issuer, 'aud': audience, 'iat': now,
                       'exp': now + timedelta(hours=1), 'token_use': 'local_mock'}, secret, algorithm='HS256')


def current_profile(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Profile:
    error = AppError(401, 'unauthorized', 'A valid bearer token is required.')
    if credentials is None or credentials.scheme.lower() != 'bearer':
        raise error
    settings = request.app.state.settings
    if settings.auth_mode == 'supabase':
        user_id = request.app.state.verifier.subject(credentials.credentials)
        profile = request.app.state.repository.profile(user_id)
        if profile is None:
            raise AppError(403, 'profile_not_provisioned', 'Your application profile has not been provisioned.')
        return profile
    try:
        claims = jwt.decode(credentials.credentials, request.app.state.mock_secret, algorithms=['HS256'],
                            issuer=settings.mock_jwt_issuer, audience=settings.mock_jwt_audience,
                            options={'require': ['sub', 'iss', 'aud', 'iat', 'exp', 'token_use']})
        if claims['token_use'] != 'local_mock':
            raise error
        user_id = UUID(claims['sub'])
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        raise error from None
    profile = request.app.state.repository.profile(user_id)
    if profile is None:
        raise error
    return profile


CurrentProfile = Annotated[Profile, Depends(current_profile)]
