"""Bounded hosted dossier checks; all database writes roll back and objects are removed."""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import insert, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.engine import make_engine
from app.devtools.provision_users import require_development, sign_in
from app.devtools.vault import load_vault
from app.devtools.verify_hosted_workflow import TestStorage
from app.main import create_app
from app.models.persistence import TemplateRow
from app.repositories.postgres import PostgresTaskRepository
from app.storage.private import SupabasePrivateStorage
from app.task_packs.simulated.rectangle import rectangle


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--confirm-project', required=True)
    parser.add_argument('--confirm-free-allowance', action='store_true', required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    if not datetime(2026, 12, 22, tzinfo=timezone.utc) <= datetime.now(timezone.utc) < datetime(2027, 1, 22, tzinfo=timezone.utc):
        raise SystemExit('Reconfirm the current billing cycle before running.')
    s = get_settings()
    require_development(s)
    url = make_url(s.database_url.get_secret_value())
    ref = 'rzzsmrstfoeeygolwnvy'
    if (args.confirm_project != ref or s.supabase_url.rstrip('/') != f'https://{ref}.supabase.co'
            or not (url.host == f'db.{ref}.supabase.co' or
                    (url.host.endswith('.pooler.supabase.com') and url.username.endswith('.' + ref)))
            or s.ai_mode != 'mock' or any((s.enable_paid_llm, s.enable_live_llm, s.enable_live_speech,
                s.enable_live_vision, s.enable_freemodel, s.enable_future_agi))):
        raise SystemExit('Hosted verification safeguards failed.')
    vault = load_vault()
    if vault['project'].rstrip('/') != s.supabase_url.rstrip('/'):
        raise SystemExit('Development identity project mismatch.')
    engine = make_engine(s)
    sessions, storage = {}, None
    success = False
    with httpx.Client(timeout=30, follow_redirects=False) as http:
        try:
            for role in ('supervisor', 'worker', 'expert', 'other-worker', 'other-supervisor'):
                sessions[role] = sign_in(http, s, vault['users'][role])
                assert sessions[role]['user']['id'] == vault['users'][role]['id']
            with engine.connect() as conn:
                transaction = conn.begin()
                try:
                    assert conn.execute(text('SELECT version_num FROM public.pramaan_alembic_version')).scalar_one() == '0006_reports'
                    factory = sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode='create_savepoint')
                    repo = PostgresTaskRepository(factory, allow_simulated=True)
                    template = rectangle()
                    existing = next((t for t in repo.templates() if t.id == template.id), None)
                    if existing:
                        assert existing.version == template.version and existing.simulated and existing.fields == template.fields
                    else:
                        # The registered synthetic fixture exists only in this rollback-only transaction.
                        conn.execute(insert(TemplateRow).values(id=template.id, version=template.version,
                            name=template.name, simulated=True, approved=False, fields=template.fields,
                            rules=template.rules, actions=template.actions))
                    site = 'Synthetic dossier verification ' + uuid4().hex
                    storage = TestStorage(SupabasePrivateStorage(s), repo, site)
                    assert storage.ready()
                    run = uuid4().hex

                    def application():
                        app = create_app(s, repository=PostgresTaskRepository(factory, allow_simulated=True), storage=storage)
                        # The rollback-only harness shares one connection. Serialize it during concurrent HTTP tests.
                        lock = asyncio.Lock()
                        @app.middleware('http')
                        async def serialize(request, call_next):
                            async with lock:
                                return await call_next(request)
                        return app

                    def call(client, method, path, role=None, key=None, expected=200, **kwargs):
                        headers = {}
                        if role:
                            headers['Authorization'] = 'Bearer ' + sessions[role]['access_token']
                        if key:
                            headers['Idempotency-Key'] = run + '-' + key
                        response = client.request(method, '/api/v1' + path, headers=headers, **kwargs)
                        if response.status_code != expected:
                            raise RuntimeError(f'Unexpected {method} status {response.status_code}, expected {expected}')
                        return response

                    with TestClient(application()) as api:
                        order = call(api, 'POST', '/work-orders', 'supervisor', 'order', 201,
                            json={'template_id': str(template.id), 'site': site, 'priority': 'low'}).json()
                        oid = order['id']
                        call(api, 'POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign',
                             json={'worker_id': vault['users']['worker']['id']})
                        call(api, 'POST', f'/work-orders/{oid}/reviewer', 'supervisor', 'reviewer',
                             json={'reviewer_id': vault['users']['expert']['id']})
                        session = call(api, 'POST', f'/work-orders/{oid}/start', 'worker', 'start').json()
                        base = '/sessions/' + session['id']
                        note = call(api, 'POST', base + '/text', 'worker', 'length-source', 202,
                            json={'text': 'Synthetic length alternatives: 12 m and 13 m.', 'field_keys': ['length']}).json()
                        context = {'asset_id': 'synthetic-rectangle', 'measurement_type': 'length', 'period': 'test'}
                        def observe(field, value, source, key):
                            return call(api, 'POST', base + '/observations', 'worker', key, 201, json={
                                'field_key': field, 'raw_value': value, 'unit': 'm',
                                'context': {**context, 'measurement_type': field},
                                'sources': [{'evidence_id': source['id'], 'modality': 'text'}]}).json()
                        first = observe('length', 12, note, 'length-a')
                        observe('length', 13, note, 'length-b')
                        state = call(api, 'GET', base, 'worker').json()
                        assert any(i['code'] == 'contradiction' for i in state['issues'])
                        call(api, 'POST', base + '/submit', 'worker', 'blocked', 409,
                             json={'expected_revision': state['revision'], 'allow_unresolved': False})
                        call(api, 'POST', base + '/confirmations', 'worker', 'confirm-length',
                             json={'observation_id': first['id'], 'expected_revision': 2, 'decision': 'confirm'})
                        width_note = call(api, 'POST', base + '/text', 'worker', 'width-source', 202,
                            json={'text': 'Synthetic width is 5 m.', 'field_keys': ['width']}).json()
                        width = observe('width', 5, width_note, 'width')
                        call(api, 'POST', base + '/confirmations', 'worker', 'confirm-width',
                             json={'observation_id': width['id'], 'expected_revision': 1, 'decision': 'confirm'})
                        preview = call(api, 'GET', base + '/reports/preview', 'worker').json()
                        assert preview['complete'] and preview['snapshot']['rules'][0]['value'] == 60
                        body = {'expected_revision': preview['session']['revision'], 'allow_unresolved': False}
                        report = call(api, 'POST', base + '/submit', 'worker', 'submit', 201, json=body).json()
                        assert call(api, 'POST', base + '/submit', 'worker', 'submit', 201, json=body).json()['id'] == report['id']
                        rid = report['id']
                        call(api, 'GET', '/reports/' + rid, expected=401)
                        call(api, 'GET', '/reports/' + rid, 'other-worker', expected=404)
                        call(api, 'GET', '/reports/' + rid, 'other-supervisor', expected=404)
                        call(api, 'GET', base + '/evidence/' + note['id'] + '/original', 'other-worker', expected=404)
                        call(api, 'POST', '/reports/' + rid + '/review', 'worker', 'denied-review', 403,
                             json={'expected_revision': 1, 'expected_session_revision': 1, 'outcome': 'reviewed',
                                   'remarks': [{'text': 'Synthetic denied review'}]})
                    # A new application instance reads the same transaction-bound database state.
                    with TestClient(application()) as api:
                        state = call(api, 'GET', base, 'expert').json()
                        assert state['status'] == 'submitted'
                        review = {'expected_revision': 1, 'expected_session_revision': state['revision'],
                                  'outcome': 'reviewed', 'remarks': [{'text': 'Synthetic review'}]}
                        call(api, 'POST', '/reports/' + rid + '/review', 'expert', 'stale', 409,
                             json={**review, 'expected_revision': 2})
                        def submit_review(key):
                            return api.post('/api/v1/reports/' + rid + '/review', json=review, headers={
                                'Authorization': 'Bearer ' + sessions['expert']['access_token'],
                                'Idempotency-Key': run + '-' + key}).status_code
                        with ThreadPoolExecutor(max_workers=2) as pool:
                            assert sorted(pool.map(submit_review, ('review-a', 'review-b'))) == [201, 409]
                        assert call(api, 'GET', base, 'supervisor').json()['status'] == 'reviewed'
                        assert call(api, 'GET', '/reports/' + rid, 'expert').json()['review']['outcome'] == 'reviewed'
                    success = True
                    print('Hosted conflict, validation, idempotency, authorization, app restart and review checks PASS')
                finally:
                    transaction.rollback()
                    print('Synthetic database transaction rolled back')
        except Exception as exc:
            print('Hosted dossier verification failed:', type(exc).__name__)
        finally:
            if storage and storage.keys:
                try:
                    bucket = quote(s.supabase_storage_bucket, safe='')
                    key = s.supabase_service_role_key.get_secret_value()
                    response = http.request('DELETE', s.supabase_url.rstrip('/') + '/storage/v1/object/' + bucket,
                        headers={'apikey': key, 'Authorization': 'Bearer ' + key}, json={'prefixes': storage.keys})
                    if response.status_code != 200:
                        raise RuntimeError('Cleanup failed')
                    print('Temporary storage cleanup PASS')
                except (httpx.HTTPError, RuntimeError):
                    success = False
                    directory = Path(__file__).resolve().parents[3] / 'local_data'
                    directory.mkdir(exist_ok=True)
                    manifest = directory / ('hosted-dossier-cleanup-' + uuid4().hex + '.json')
                    manifest.write_text(json.dumps({'project': ref, 'keys': storage.keys}), encoding='utf-8')
                    print('Temporary object cleanup requires review. Private local manifest saved.')
            for session in sessions.values():
                try:
                    r = http.post(s.supabase_url.rstrip('/') + '/auth/v1/logout', params={'scope': 'local'},
                        headers={'apikey': s.supabase_publishable_key.get_secret_value(),
                                 'Authorization': 'Bearer ' + session['access_token']})
                    if r.status_code != 204:
                        success = False
                except httpx.HTTPError:
                    success = False
            engine.dispose()
    if not success:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
