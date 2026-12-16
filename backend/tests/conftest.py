import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import issue_mock_token
from app.main import create_app
from app.repositories.mock import MOCK_USERS

TEST_SECRET = 'test-only-signing-secret-with-at-least-32-characters'


@pytest.fixture
def test_signing_secret():
    return TEST_SECRET


@pytest.fixture
def settings():
    return Settings(_env_file=None, app_env='test', mock_jwt_secret=TEST_SECRET,
                    cors_allowed_origins=['http://localhost:3000'])


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def headers(settings):
    def for_user(name, key=None):
        token = issue_mock_token(MOCK_USERS[name], TEST_SECRET, settings.mock_jwt_issuer, settings.mock_jwt_audience)
        result = {'Authorization': f'Bearer {token}'}
        if key is not None:
            result['Idempotency-Key'] = key
        return result
    return for_user
