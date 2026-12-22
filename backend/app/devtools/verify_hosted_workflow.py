"""Run the real UI against a rollback-only hosted development transaction."""
import argparse
import json
import logging
import os
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text
import uvicorn
from sqlalchemy.orm import sessionmaker

from app.core.config import ROOT, get_settings
from app.database.engine import make_engine
from app.devtools.provision_users import require_development
from app.devtools.vault import load_vault
from app.main import create_app
from app.repositories.postgres import PostgresTaskRepository
from app.storage.private import SupabasePrivateStorage


class TestStorage:
    def __init__(self, store, repo, site):
        self.store, self.repo, self.site = store, repo, site
        self.keys = []

    def ready(self):
        return self.store.ready()

    def get(self, key):
        return self.store.get(key)

    def put(self, key, data, mime):
        parts = key.split('/')
        if len(parts) != 4 or parts[0] != 'sessions':
            raise RuntimeError('Unexpected test object')
        session = self.repo.session(UUID(parts[1]))
        order = self.repo.order(session.order_id) if session else None
        if not order or order.order.site != self.site:
            raise RuntimeError('Object does not belong to this test')
        self.keys.append(key)
        self.store.put(key, data, mime)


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
    node = shutil.which('node')
    if not node:
        raise SystemExit('Node is required.')
    api_socket = socket.socket()
    api_socket.bind(('127.0.0.1', 0))
    api_socket.listen(128)
    api_url = 'http://127.0.0.1:' + str(api_socket.getsockname()[1])
    with socket.socket() as port:
        port.bind(('127.0.0.1', 0))
        frontend_port = port.getsockname()[1]
    frontend_url = 'http://127.0.0.1:' + str(frontend_port)
    settings = s.model_copy(update={'cors_allowed_origins': [frontend_url]})
    engine = make_engine(settings)
    server = thread = vite = store = None
    success = False
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(text('SET TRANSACTION READ ONLY'))
                tables = connection.execute(text(
                    "SELECT to_regclass('pramaan.reports'), to_regclass('pramaan.expert_reviews')"
                )).one()
                if not all(tables):
                    raise SystemExit('Hosted verification stopped. Migration 0006_reports requires approval.')
                transaction.rollback()
                transaction = connection.begin()
                repo = PostgresTaskRepository(sessionmaker(bind=connection, expire_on_commit=False,
                    join_transaction_mode='create_savepoint'), allow_simulated=True)
                site = 'Synthetic verification ' + uuid4().hex
                store = TestStorage(SupabasePrivateStorage(settings), repo, site)
                if not store.ready():
                    raise RuntimeError('Private bucket unavailable')
                templates = [t for t in repo.templates() if t.simulated and
                             any(f.get('key') == 'sample_note' for f in t.fields)]
                if not templates:
                    raise RuntimeError('Registered synthetic template unavailable')
                app = create_app(settings, repository=repo, storage=store)
                # The test shares one transaction-bound connection. Serialize requests.
                lock = None
                @app.middleware('http')
                async def serialize(request, call_next):
                    nonlocal lock
                    if lock is None:
                        import asyncio
                        lock = asyncio.Lock()
                    started = time.monotonic()
                    async with lock:
                        response = await call_next(request)
                        if time.monotonic() - started > 5:
                            print('Slow verification request', request.method, getattr(request.scope.get('route'), 'path', 'unmatched'),
                                  response.status_code, round(time.monotonic() - started, 1), flush=True)
                        return response
                server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False,
                                                       log_level='critical', lifespan='on'))
                thread = threading.Thread(target=server.run, kwargs={'sockets': [api_socket]}, daemon=True)
                thread.start()
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.1)
                if not server.started:
                    raise RuntimeError('Local API did not start')
                with httpx.Client(timeout=30, follow_redirects=False) as http:
                    if http.get(api_url + '/api/v1/ready').status_code != 200:
                        raise RuntimeError('Backend readiness failed')
                print('Hosted backend readiness PASS', flush=True)
                env = os.environ.copy()
                env.update(VITE_DATA_MODE='live', VITE_API_BASE_URL=api_url + '/api/v1',
                           VITE_SUPABASE_URL=s.supabase_url,
                           VITE_SUPABASE_ANON_KEY=s.supabase_publishable_key.get_secret_value())
                flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                vite = subprocess.Popen([node, 'node_modules/vite/bin/vite.js', '--host', '127.0.0.1',
                    '--port', str(frontend_port), '--strictPort'], cwd=ROOT / 'frontend', env=env,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                with httpx.Client(timeout=2, follow_redirects=False) as http:
                    for _ in range(100):
                        try:
                            if http.get(frontend_url).status_code == 200:
                                break
                        except httpx.HTTPError:
                            pass
                        time.sleep(0.2)
                    else:
                        raise RuntimeError('Local frontend did not start')
                shots = ROOT / 'docs' / 'frontend' / 'phase9_5_screenshots'
                shots.mkdir(parents=True, exist_ok=True)
                payload = {'frontend': frontend_url, 'api': api_url, 'supabase': s.supabase_url.rstrip('/'),
                           'site': site, 'template': templates[0].name, 'screenshots': None,
                           'users': {role: vault['users']['administrator' if role == 'admin' else role]
                                     for role in ('supervisor', 'worker', 'expert', 'admin')}}
                result = subprocess.run([node, 'qa/hosted-workflow.mjs'], cwd=ROOT / 'frontend',
                    input=json.dumps(payload), text=True, capture_output=True, timeout=900, creationflags=flags)
                # The browser script emits stage labels only.
                print(result.stdout, end='', flush=True)
                success = result.returncode == 0
            finally:
                if server:
                    server.should_exit = True
                if thread:
                    thread.join(timeout=30)
                if vite:
                    vite.terminate()
                    try:
                        vite.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        vite.kill()
                        vite.wait()
                transaction.rollback()
                print('Synthetic database transaction rolled back', flush=True)
    except Exception as exc:
        print('Verification failed', type(exc).__name__, flush=True)
        success = False
    finally:
        api_socket.close()
        if store and store.keys:
            try:
                bucket = quote(s.supabase_storage_bucket, safe='')
                key = s.supabase_service_role_key.get_secret_value()
                with httpx.Client(timeout=30, follow_redirects=False) as http:
                    response = http.request('DELETE', s.supabase_url.rstrip('/') + '/storage/v1/object/' + bucket,
                        headers={'apikey': key, 'Authorization': 'Bearer ' + key}, json={'prefixes': store.keys})
                if response.status_code != 200:
                    raise RuntimeError('Cleanup failed')
                print('Temporary storage cleanup PASS', flush=True)
            except Exception:
                path = ROOT / 'local_data' / ('hosted-workflow-cleanup-' + uuid4().hex + '.json')
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps({'project': args.confirm_project, 'keys': store.keys}), encoding='utf-8')
                print('Cleanup requires review. Private local manifest saved.', flush=True)
                success = False
        engine.dispose()
    if not success:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
