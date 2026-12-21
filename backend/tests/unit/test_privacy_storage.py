import httpx
import pytest

from app.core.config import Settings
from app.core.errors import AppError
from app.storage.private import SupabasePrivateStorage


def test_private_bucket_required_and_authenticated_reads(monkeypatch):
    settings = Settings(_env_file=None, app_env='test', supabase_url='https://synthetic.invalid',
                        supabase_service_role_key='synthetic-test-key', supabase_storage_bucket='evidence')
    store = SupabasePrivateStorage(settings)
    calls = []
    private = False
    def get(url, **kwargs):
        calls.append(('get', url))
        assert kwargs['follow_redirects'] is False
        if '/bucket/' in url:
            return httpx.Response(200, json={'public': not private})
        assert '/object/authenticated/' in url
        return httpx.Response(200, content=b'synthetic')
    def post(url, **kwargs):
        calls.append(('post', url))
        assert kwargs['headers']['x-upsert'] == 'false'
        return httpx.Response(201)
    monkeypatch.setattr(httpx, 'get', get)
    monkeypatch.setattr(httpx, 'post', post)
    with pytest.raises(AppError):
        store.put('synthetic/object', b'synthetic', 'text/plain')
    assert not any(method == 'post' for method, _ in calls)
    private = True
    store.put('synthetic/object', b'synthetic', 'text/plain')
    assert store.get('synthetic/object') == b'synthetic'
    assert not any('/public/' in url or '/sign/' in url for _, url in calls)
