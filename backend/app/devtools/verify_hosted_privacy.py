"""Bounded synthetic privacy check. All database writes remain in a rolled-back transaction."""
import argparse
import json
import logging
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import ROOT, get_settings
from app.database.engine import make_engine
from app.devtools.provision_users import require_development, sign_in
from app.devtools.vault import load_vault
from app.main import create_app
from app.privacy import POLICIES, task_policy
from app.repositories.postgres import PostgresTaskRepository
from app.storage.private import SupabasePrivateStorage


class CheckFailed(Exception):
    pass


def check(ok: bool, label: str) -> None:
    if not ok:
        raise CheckFailed(label)
    print(label, 'PASS')


class TrackedStorage:
    def __init__(self, storage):
        self.storage = storage
        self.keys = []

    def ready(self):
        return self.storage.ready()

    def put(self, key, data, mime):
        # Only keys generated for a newly created test session can reach this wrapper.
        if not key.startswith(self.prefix):
            raise CheckFailed('unexpected_storage_key')
        self.keys.append(key)
        self.storage.put(key, data, mime)

    def get(self, key):
        return self.storage.get(key)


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
    if (s.supabase_url.rstrip('/') != 'https://' + args.confirm_project + '.supabase.co'
            or s.ai_mode != 'mock' or s.enable_paid_llm or s.enable_live_llm
            or s.enable_live_speech or s.enable_live_vision or s.enable_freemodel or s.enable_future_agi):
        raise SystemExit('Configuration does not meet the verification safeguards.')
    vault = load_vault()
    if vault['project'].rstrip('/') != s.supabase_url.rstrip('/'):
        raise SystemExit('Development identity project mismatch.')
    store = TrackedStorage(SupabasePrivateStorage(s))
    sessions, engine, failed = {}, None, False
    with httpx.Client(timeout=20, follow_redirects=False) as http:
        try:
            check(store.ready(), 'private_bucket')
            for role in ('supervisor', 'worker', 'other-worker', 'other-supervisor', 'expert'):
                sessions[role] = sign_in(http, s, vault['users'][role])
                check(sessions[role]['user']['id'] == vault['users'][role]['id'], role + '_identity')
            def headers(role, key=None):
                h = {'Authorization': 'Bearer ' + sessions[role]['access_token']}
                if key:
                    h['Idempotency-Key'] = key
                return h
            engine = make_engine(s)
            with engine.connect() as connection:
                transaction = connection.begin()
                try:
                    grants = connection.execute(text(
                        "SELECT count(*) FROM information_schema.role_table_grants "
                        "WHERE table_schema='pramaan' AND grantee IN ('anon','authenticated')"
                    )).scalar_one()
                    check(grants == 0, 'private_schema_no_client_table_grants')
                    factory = sessionmaker(bind=connection, expire_on_commit=False,
                                           join_transaction_mode='create_savepoint')
                    repo = PostgresTaskRepository(factory, allow_simulated=True)
                    template = next((t for t in repo.templates() if t.simulated
                                     and (t.id, t.version) in POLICIES), None)
                    check(template is not None, 'synthetic_template')
                    field = task_policy(template).required[0]
                    app = create_app(s, repository=repo, storage=store)
                    with TestClient(app) as api:
                        run = uuid4().hex
                        def call(method, path, role=None, key=None, expected=200, **kwargs):
                            response = api.request(method, '/api/v1' + path,
                                headers=headers(role, key) if role else {}, **kwargs)
                            check(response.status_code == expected, method + '_' + str(expected))
                            return response
                        order = call('POST', '/work-orders', 'supervisor', run + '-create', 201,
                            json={'template_id': str(template.id), 'site': 'Synthetic privacy verification',
                                  'priority': 'low'}).json()
                        oid = order['id']
                        call('POST', '/work-orders/' + oid + '/assign', 'supervisor', run + '-assign',
                             json={'worker_id': vault['users']['worker']['id']})
                        call('POST', '/work-orders/' + oid + '/reviewer', 'supervisor', run + '-reviewer',
                             json={'reviewer_id': vault['users']['expert']['id']})
                        session = call('POST', '/work-orders/' + oid + '/start', 'worker', run + '-start').json()
                        base = '/sessions/' + session['id']
                        store.prefix = 'sessions/' + session['id'] + '/'
                        evidence = call('POST', base + '/text', 'worker', run + '-text', 202,
                            json={'text': 'Synthetic sample note', 'field_keys': [field]}).json()
                        original = base + '/evidence/' + evidence['id'] + '/original'
                        result = call('GET', original, 'worker')
                        check(result.content == b'Synthetic sample note', 'authorized_original')
                        call('GET', original, 'other-worker', expected=404)
                        call('GET', original, 'other-supervisor', expected=404)
                        call('GET', original, 'expert')
                        call('GET', original, expected=401)
                        call('POST', base + '/text', 'supervisor', run + '-denied', 403,
                             json={'text': 'Synthetic sample note', 'field_keys': [field]})
                        call('POST', base + '/text', 'worker', run + '-private', 422,
                             json={'text': 'synthetic@example.invalid', 'field_keys': [field]})
                        call('POST', base + '/text', 'worker', run + '-field', 422,
                             json={'text': 'Synthetic sample note', 'field_keys': ['unregistered_field']})
                        duplicate = call('POST', base + '/text', 'worker', run + '-text', 202,
                            json={'text': 'Synthetic sample note', 'field_keys': [field]}).json()
                        check(duplicate['id'] == evidence['id'], 'idempotent_upload')
                        check(len(store.keys) == 1, 'single_private_object')
                        bucket = quote(s.supabase_storage_bucket, safe='')
                        key = quote(store.keys[0], safe='/')
                        base_url = s.supabase_url.rstrip('/') + '/storage/v1/object/'
                        public = http.get(base_url + 'public/' + bucket + '/' + key)
                        check(public.status_code in (400, 401, 403, 404), 'public_object_denied')
                        direct = http.get(base_url + 'authenticated/' + bucket + '/' + key,
                            headers={'apikey': s.supabase_publishable_key.get_secret_value(),
                                     'Authorization': 'Bearer ' + sessions['other-worker']['access_token']})
                        check(direct.status_code in (400, 401, 403, 404), 'direct_cross_user_denied')
                finally:
                    transaction.rollback()
                    print('synthetic_database_transaction_rolled_back')
        except CheckFailed as exc:
            failed = True
            print('Verification failed', exc.args[0])
        except Exception as exc:
            failed = True
            print('Verification failed', type(exc).__name__)
        finally:
            if store.keys:
                try:
                    bucket = quote(s.supabase_storage_bucket, safe='')
                    r = http.request('DELETE', s.supabase_url.rstrip('/') + '/storage/v1/object/' + bucket,
                        headers={'apikey': s.supabase_service_role_key.get_secret_value(),
                                 'Authorization': 'Bearer ' + s.supabase_service_role_key.get_secret_value()},
                        json={'prefixes': store.keys})
                    check(r.status_code == 200, 'temporary_object_cleanup')
                except Exception:
                    failed = True
                    path = ROOT / 'local_data' / 'hosted-privacy-cleanup.json'
                    path.parent.mkdir(exist_ok=True)
                    path.write_text(json.dumps({'project': args.confirm_project, 'keys': store.keys}), encoding='utf-8')
                    print('Cleanup requires review. Private local manifest saved.')
            for role, session in sessions.items():
                try:
                    r = http.post(s.supabase_url.rstrip('/') + '/auth/v1/logout', params={'scope': 'local'},
                        headers={'apikey': s.supabase_publishable_key.get_secret_value(),
                                 'Authorization': 'Bearer ' + session['access_token']})
                    if r.status_code != 204:
                        failed = True
                        print(role, 'signout failed', r.status_code)
                except Exception:
                    failed = True
                    print(role, 'signout failed')
            if engine:
                engine.dispose()
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
