import httpx
import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.storage.private import SupabasePrivateStorage


def storage():
    settings = Settings(_env_file=None, supabase_url='https://example.test',
                        supabase_storage_bucket='private', supabase_service_role_key='test-service-key')
    return SupabasePrivateStorage(settings)


def response(status, data=None, content=b''):
    return httpx.Response(status, json=data, content=content if data is None else None)


def test_private_storage_refuses_public_bucket(monkeypatch):
    monkeypatch.setattr(httpx, 'get', lambda *a, **kw: response(200, {'public': True}))
    store = storage()
    assert not store.ready()
    with pytest.raises(AppError) as error:
        store.put('synthetic/key', b'data', 'text/plain')
    assert error.value.status == 503


def test_immutable_storage_upload_and_retry(monkeypatch):
    calls = []
    def get(url, **kwargs):
        if '/bucket/' in url:
            return response(200, {'public': False})
        return response(200, content=b'data')
    def post(url, **kwargs):
        calls.append(kwargs)
        return response(409, {'error': 'exists'})
    monkeypatch.setattr(httpx, 'get', get)
    monkeypatch.setattr(httpx, 'post', post)
    store = storage()
    store.put('synthetic/key', b'data', 'text/plain')
    assert calls[0]['headers']['x-upsert'] == 'false'
    assert store.get('synthetic/key') == b'data'
    with pytest.raises(AppError):
        store.put('synthetic/key', b'different', 'text/plain')
