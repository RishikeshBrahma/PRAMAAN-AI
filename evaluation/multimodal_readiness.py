"""Run a synthetic workflow in two application processes on disposable local PostgreSQL.

Requires PostgreSQL binaries. Never reads the project's database URL or contacts providers.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT)]
if __name__ == '__main__':
    # The application module has a default app at import time. Prevent its settings
    # from enabling live services or connecting to a project database.
    os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
                      AI_MODE='mock', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false',
                      ENABLE_LIVE_VISION='false', ENABLE_PAID_LLM='false', ENABLE_FUTURE_AGI='false')
from app.core.config import Settings
from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import Scope, Status
from app.ai.providers.router import ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.ai.providers.text import TextExtraction
from app.main import create_app
from app.models.persistence import ProfileRow, TemplateRow
from app.repositories.mock import InMemoryTaskRepository, MOCK_USERS
from app.repositories.postgres import PostgresTaskRepository
from app.task_packs.simulated.rectangle import rectangle
from evaluation.multimodal_scenario import Scenario, SECRET, SyntheticAdapter, SyntheticOCR, registrations
from uuid import uuid4


def health_restart_check(registry, stage):
    scope = Scope.provider_wide('openai')
    adapter = SyntheticAdapter('text', AdapterFailure(status=429, code='insufficient_quota'))
    router = ProviderRouter(fixture_settings(), registry, (
        Registration(Scope('openai', 'synthetic', 'text'), adapter, billing='free'),))
    if stage == 'resume':
        assert registry.inspect(scope).status == Status.QUOTA_EXHAUSTED
    for _ in range(2):
        try:
            asyncio.run(router.route(RouteRequest(uuid4(), 'text', 'synthetic', consent=True), TextExtraction))
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError('Unavailable provider returned a result')
    assert adapter.calls == (1 if stage == 'begin' else 0)
    if stage == 'resume':
        registry.admin(scope, disabled=False)
        assert registry.inspect(scope).status == Status.AVAILABLE
    return {'status_verified': True, 'mock_attempts': adapter.calls}


class FixtureStorage:
    """Test-only files retained across the two application processes."""
    def __init__(self, root):
        self.root = Path(root).resolve()

    def path(self, key):
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError('Invalid fixture path')
        return path

    def ready(self):
        return True

    def put(self, key, data, mime):
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open('xb') as stream:
                stream.write(data)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ValueError('Fixture object conflict') from None

    def get(self, key):
        return self.path(key).read_bytes()


def fixture_settings():
    return Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
        ai_mode='mock', enable_live_llm=False, enable_live_speech=False, enable_live_vision=False,
        enable_paid_llm=False, enable_future_agi=False, enable_local_ocr=True, mock_jwt_secret=SECRET,
        log_level='WARNING')


def fixture_app(repository=None, storage=None):
    app = create_app(fixture_settings(), repository=repository or InMemoryTaskRepository(),
                     storage=storage, provider_registrations=registrations())
    app.state.image_service.ocr = SyntheticOCR()
    return app


def worker(stage, directory):
    directory = Path(directory)
    # This URL is constructed by the parent for its own loopback test cluster.
    url = make_url(os.environ['PRAMAAN_FIXTURE_DATABASE_URL'])
    if (url.drivername != 'postgresql+psycopg' or url.host != '127.0.0.1' or url.username != 'pramaan_test'
            or url.database != 'postgres' or not url.port or url.password or url.query):
        raise ValueError('Only the isolated loopback fixture database is permitted')
    engine = create_engine(url, hide_parameters=True)
    try:
        repo = PostgresTaskRepository(sessionmaker(bind=engine, expire_on_commit=False), allow_simulated=True)
        app = fixture_app(repo, FixtureStorage(directory / 'objects'))
        with TestClient(app) as client:
            if os.environ.get('PRAMAAN_FIXTURE_DOSSIERS') == '1':
                from evaluation.dossier_scenario import begin, finish
                if stage == 'begin':
                    saved = begin(client, fixture_settings(), exercise_race=True)
                    (directory / 'dossier-state.json').write_text(json.dumps(saved), encoding='utf-8')
                    result = {'submitted': True, 'version': saved['revision']}
                else:
                    saved = json.loads((directory / 'dossier-state.json').read_text(encoding='utf-8'))
                    result = finish(client, fixture_settings(), saved)
                (directory / (stage + '.json')).write_text(json.dumps(result), encoding='utf-8')
                return
            if os.environ.get('PRAMAAN_FIXTURE_WORKFLOW') == '1':
                from evaluation.workflow_client import WorkflowClient
                client = WorkflowClient(client)
            scenario = Scenario(client, fixture_settings())
            if stage == 'begin':
                saved = scenario.begin()
                if os.environ.get('PRAMAAN_FIXTURE_WORKFLOW') == '1':
                    event = scenario.call('POST', '/sessions/' + saved['session'] + '/workflow',
                        key='restart-pause', json={'kind': 'interrupt'})
                    scenario.check(event['error_code'] == 'user_interrupted', 'workflow interruption persisted')
                    saved['pause_revision'] = event['session']['revision']
                (directory / 'state.json').write_text(json.dumps(saved), encoding='utf-8')
            else:
                saved = json.loads((directory / 'state.json').read_text(encoding='utf-8'))
                if os.environ.get('PRAMAAN_FIXTURE_WORKFLOW') == '1':
                    base = '/sessions/' + saved['session'] + '/workflow'
                    replay = scenario.call('POST', base, key='restart-pause', json={'kind': 'interrupt'})
                    scenario.check(replay['error_code'] == 'user_interrupted' and
                        replay['session']['revision'] == saved['pause_revision'], 'interruption replay after restart')
                    resumed = scenario.call('POST', base, key='restart-resume', json={'kind': 'resume'})
                    scenario.check(resumed['outcome'] == 'conflict' and
                        resumed['session']['revision'] == saved['pause_revision'], 'workflow resumed from PostgreSQL')
                scenario.resume(saved)
            metrics = scenario.metrics()
            metrics['persistent_health'] = health_restart_check(app.state.provider_router.registry, stage)
            (directory / (stage + '.json')).write_text(json.dumps(metrics), encoding='utf-8')
    finally:
        engine.dispose()


def run_cluster(bin_dir, regression=False, workflow=False, dossiers=False):
    binaries = Path(bin_dir).resolve()
    suffix = '.exe' if os.name == 'nt' else ''
    def binary(name):
        path = binaries / (name + suffix)
        if not path.is_file():
            raise ValueError('PostgreSQL binaries directory is invalid')
        return str(path)
    with tempfile.TemporaryDirectory(prefix='pramaan-multimodal-') as tmp:
        root = Path(tmp)
        data = root / 'cluster'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        def run(args):
            subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
        run([binary('initdb'), '-D', str(data), '-U', 'pramaan_test', '--auth=trust', '--locale=C', '--encoding=UTF8'])
        control = binary('pg_ctl')
        run([control, '-D', str(data), '-l', str(root / 'postgres.log'), '-o',
             f'-h 127.0.0.1 -p {port}', '-w', 'start'])
        try:
            url = f'postgresql+psycopg://pramaan_test@127.0.0.1:{port}/postgres'
            engine = create_engine(url, hide_parameters=True)
            try:
                with engine.begin() as connection:
                    config = Config(str(ROOT / 'alembic.ini'))
                    config.attributes['connection'] = connection
                    command.upgrade(config, 'head')
                    for name, uid in MOCK_USERS.items():
                        role = 'worker' if name == 'other-worker' else 'supervisor' if name == 'other-supervisor' else name
                        connection.execute(insert(ProfileRow).values(id=uid, role=role))
                    template = rectangle()
                    connection.execute(insert(TemplateRow).values(id=template.id, version=template.version,
                        name=template.name, simulated=True, approved=False, fields=template.fields,
                        rules=template.rules, actions=template.actions))
            finally:
                engine.dispose()
            env = os.environ.copy()
            env['PRAMAAN_FIXTURE_DATABASE_URL'] = url
            env['PRAMAAN_FIXTURE_WORKFLOW'] = '1' if workflow else '0'
            env['PRAMAAN_FIXTURE_DOSSIERS'] = '1' if dossiers else '0'
            for stage in ('begin', 'resume'):
                subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', stage, str(root)],
                               env=env, cwd=ROOT, check=True)
            results = {stage: json.loads((root / (stage + '.json')).read_text(encoding='utf-8'))
                       for stage in ('begin', 'resume')}
            if regression:
                env.pop('PRAMAAN_TEST_POSTGRES_BIN', None)
                env.pop('PRAMAAN_FIXTURE_WORKFLOW', None)
                env.pop('PRAMAAN_FIXTURE_DOSSIERS', None)
                env.update(DATABASE_URL=url, APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory',
                           AI_MODE='mock', ENABLE_PAID_LLM='false', ENABLE_LIVE_LLM='false',
                           ENABLE_LIVE_SPEECH='false', ENABLE_LIVE_VISION='false', ENABLE_FUTURE_AGI='false',
                           RUN_POSTGRES_TESTS='1', RUN_SUPABASE_STORAGE_TESTS='0', MOCK_JWT_SECRET=SECRET)
                report = root / 'regression.xml'
                completed = subprocess.run([sys.executable, '-m', 'pytest', 'backend/tests', '-q',
                                            '--junitxml=' + str(report)],
                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
                if completed.returncode:
                    raise RuntimeError('Isolated regression failed:\n' + completed.stdout[-6000:])
                results['regression'] = completed.stdout.strip().splitlines()[-1]
                results['skipped_tests'] = [
                    {'test': case.get('classname', '') + '.' + case.get('name', ''),
                     'reason': case.find('skipped').get('message', '')}
                    for case in ET.parse(report).iter('testcase') if case.find('skipped') is not None
                ]
            return results
        finally:
            run([control, '-D', str(data), '-m', 'fast', '-w', 'stop'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--postgres-bin', help='Directory containing initdb and pg_ctl')
    parser.add_argument('--regression', action='store_true', help='Also run backend tests against the isolated cluster')
    parser.add_argument('--workflow', action='store_true', help='Route processing events through the Phase 7 workflow')
    parser.add_argument('--dossiers', action='store_true', help='Run the Phase 8 review and rework scenario across restart')
    parser.add_argument('--worker', choices=['begin', 'resume'], help=argparse.SUPPRESS)
    parser.add_argument('directory', nargs='?', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker, args.directory)
    elif args.postgres_bin:
        print(json.dumps(run_cluster(args.postgres_bin, args.regression, args.workflow, args.dossiers), indent=2))
    else:
        parser.error('Specify --postgres-bin for an isolated restart test.')


if __name__ == '__main__':
    main()
