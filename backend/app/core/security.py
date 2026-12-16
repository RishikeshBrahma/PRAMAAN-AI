from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError
from app.schemas.tasks import Profile

bearer = HTTPBearer(auto_error=False, scheme_name='bearerAuth', bearerFormat='JWT')


def issue_mock_token(user_id: UUID, secret: str, issuer: str, audience: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub': str(user_id), 'iss': issuer, 'aud': audience, 'iat': now,
                       'exp': now + timedelta(hours=1), 'token_use': 'local_mock'}, secret, algorithm='HS256')


def current_profile(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Profile:
    error = AppError(401, 'unauthorized', 'A valid bearer token is required.')
    if credentials is None or credentials.scheme.lower() != 'bearer':
        raise error
    settings = request.app.state.settings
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
