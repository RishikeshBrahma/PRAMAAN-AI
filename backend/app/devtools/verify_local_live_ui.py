"""Exercise the live UI against an isolated local PostgreSQL cluster and fake Auth."""
import argparse
import base64
import json
import logging
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--postgres-bin', required=True)
    parser.add_argument('--production', action='store_true')
    parser.add_argument('--no-screenshots', action='store_true', help='Do not overwrite reference screenshots')
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    # Override the root development settings before importing the application.
    os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
        AI_MODE='mock', ENABLE_PAID_LLM='false', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false',
        ENABLE_LIVE_VISION='false', ENABLE_FREEMODEL='false', ENABLE_FUTURE_AGI='false')
    import uvicorn
    import httpx
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, insert
    from sqlalchemy.orm import sessionmaker
    from app.core.config import ROOT, Settings
    from app.core.security import issue_mock_token
    from app.main import create_app
    from app.models.persistence import ProfileRow, TemplateRow
    from app.repositories.mock import InMemoryTaskRepository, MOCK_USERS
    from app.repositories.postgres import PostgresTaskRepository
    from app.storage.private import MemoryEvidenceStorage

    binaries = Path(args.postgres_bin).resolve()
    suffix = '.exe' if os.name == 'nt' else ''
    def binary(name):
        path = binaries / (name + suffix)
        if not path.is_file():
            raise ValueError('Invalid PostgreSQL binary directory')
        return str(path)
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    def run(command):
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=90, creationflags=flags)
    def free_port():
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            return sock.getsockname()[1]

    node = shutil.which('node')
    if not node:
        raise SystemExit('Node is required')
    with tempfile.TemporaryDirectory(prefix='pramaan-live-ui-') as tmp:
        root = Path(tmp)
        data = root / 'cluster'
        run([binary('initdb'), '-D', str(data), '-U', 'pramaan_test', '--auth=trust', '--locale=C', '--encoding=UTF8'])
        port = free_port()
        control = binary('pg_ctl')
        run([control, '-D', str(data), '-l', str(root / 'postgres.log'), '-o',
             f'-h 127.0.0.1 -p {port}', '-w', 'start'])
        engine = server = thread = vite = None
        try:
            engine = create_engine(f'postgresql+psycopg://pramaan_test@127.0.0.1:{port}/postgres',
                                   hide_parameters=True)
            template = InMemoryTaskRepository().templates()[0]
            with engine.begin() as connection:
                config = Config(str(ROOT / 'alembic.ini'))
                config.attributes['connection'] = connection
                command.upgrade(config, 'head')
                for name, uid in MOCK_USERS.items():
                    role = 'worker' if name == 'other-worker' else 'supervisor' if name == 'other-supervisor' else name
                    connection.execute(insert(ProfileRow).values(id=uid, role=role))
                connection.execute(insert(TemplateRow).values(id=template.id, version=template.version,
                    name=template.name, simulated=True, approved=False, fields=template.fields,
                    rules=template.rules, actions=template.actions))
            frontend = f'http://127.0.0.1:{free_port()}'
            api_socket = socket.socket()
            api_socket.bind(('127.0.0.1', 0))
            api_socket.listen(128)
            api = f'http://127.0.0.1:{api_socket.getsockname()[1]}'
            secret = 'isolated-local-ui-fixture-signing-secret'
            settings = Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
                ai_mode='mock', mock_jwt_secret=secret, cors_allowed_origins=[frontend],
                enable_paid_llm=False, enable_live_llm=False, enable_live_speech=False,
                enable_live_vision=False, enable_freemodel=False, enable_future_agi=False)
            repo = PostgresTaskRepository(sessionmaker(bind=engine, expire_on_commit=False), allow_simulated=True)
            app = create_app(settings, repository=repo, storage=MemoryEvidenceStorage())
            server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, log_level='critical'))
            thread = threading.Thread(target=server.run, kwargs={'sockets': [api_socket]}, daemon=True)
            thread.start()
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.1)
            else:
                raise RuntimeError('Local API did not start')
            env = os.environ.copy()
            env.update(VITE_DATA_MODE='live', VITE_API_BASE_URL=api + '/api/v1',
                       VITE_SUPABASE_URL='https://fixture.supabase.co',
                       VITE_SUPABASE_ANON_KEY='sb_publishable_fixture')
            frontend_port = frontend.rsplit(':', 1)[1]
            vite_command = [node, 'node_modules/vite/bin/vite.js']
            if args.production:
                output = str(root / 'frontend-dist')
                subprocess.run([*vite_command, 'build', '--outDir', output], cwd=ROOT / 'frontend', env=env,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=90, creationflags=flags)
                vite_command.extend(['preview', '--outDir', output])
            vite = subprocess.Popen([*vite_command, '--host', '127.0.0.1',
                '--port', frontend_port, '--strictPort'], cwd=ROOT / 'frontend', env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
            with httpx.Client(timeout=2, trust_env=False) as client:
                if client.get(api + '/api/v1/ready').status_code != 200:
                    raise RuntimeError('Local backend readiness failed')
                for _ in range(100):
                    try:
                        if client.get(frontend).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.2)
                else:
                    raise RuntimeError('Local frontend did not start')
            shots = ROOT / 'docs/frontend/phase9_5_screenshots'
            shots.mkdir(parents=True, exist_ok=True)
            users = {name: {'id': str(uid), 'email': name + '@example.invalid', 'password': 'fixture',
                'refresh_token': 'fixture-' + name,
                'token': issue_mock_token(uid, secret, settings.mock_jwt_issuer, settings.mock_jwt_audience)}
                for name, uid in MOCK_USERS.items()}
            payload = {'fixture': True, 'frontend': frontend, 'api': api, 'supabase': 'https://fixture.supabase.co',
                'site': 'Synthetic verification', 'template': template.name,
                'screenshots': None if args.no_screenshots else str(shots), 'users': users}
            import pymupdf
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((72, 72), 'Synthetic evidence document')
                payload['pdf'] = base64.b64encode(pdf.tobytes()).decode('ascii')
            result = subprocess.run([node, 'qa/hosted-workflow.mjs'], cwd=ROOT / 'frontend',
                input=json.dumps(payload), text=True, capture_output=True, timeout=900, creationflags=flags)
            print(result.stdout, end='', flush=True)
            if result.returncode:
                raise SystemExit(1)
        finally:
            if server:
                server.should_exit = True
            if thread:
                thread.join(timeout=30)
            if vite:
                vite.terminate()
                vite.wait(timeout=10)
            if engine:
                engine.dispose()
            run([control, '-D', str(data), '-m', 'fast', '-w', 'stop'])
            print('Disposable local PostgreSQL stopped', flush=True)


if __name__ == '__main__':
    main()
