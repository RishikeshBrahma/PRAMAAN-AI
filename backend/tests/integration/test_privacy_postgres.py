"""Opt-in isolated PostgreSQL verification. Never accepts a project database URL."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.schema import CreateSchema

from app.models.persistence import Base, ProfileRow, TemplateRow
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import rectangle

ROOT = Path(__file__).resolve().parents[3]


def run_worker(stage, root):
    from concurrent.futures import ThreadPoolExecutor
    from fastapi.testclient import TestClient
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import sessionmaker
    from evaluation.dossier_scenario import begin, finish
    from evaluation.multimodal_readiness import FixtureStorage, fixture_app, fixture_settings
    from evaluation.multimodal_scenario import Scenario
    from app.repositories.postgres import PostgresTaskRepository

    url = make_url(os.environ['PRAMAAN_PRIVACY_FIXTURE_URL'])
    if (url.drivername != 'postgresql+psycopg' or url.host != '127.0.0.1'
            or url.username != 'pramaan_test' or url.database != 'postgres'
            or not url.port or url.password or url.query):
        raise ValueError('Only the isolated loopback fixture database is permitted')
    engine = create_engine(url, hide_parameters=True)
    try:
        repo = PostgresTaskRepository(sessionmaker(bind=engine, expire_on_commit=False), allow_simulated=True)
        settings = fixture_settings()
        app = fixture_app(repo, FixtureStorage(Path(root) / 'objects'))
        with TestClient(app) as client:
            s = Scenario(client, settings)
            if stage == 'begin':
                def before_submit(scenario, base, preview):
                    import pymupdf
                    with pymupdf.open() as pdf:
                        page = pdf.new_page()
                        page.insert_text((40, 60), 'length: 12 m')
                        page.insert_text((40, 90), 'synthetic@example.invalid')
                        data = pdf.tobytes()
                    upload = scenario.call('POST', base + '/evidence', key='private-pdf', expected=202,
                        data={'modality': 'document', 'field_keys': 'length', 'purpose': 'human_correction'},
                        files={'file': ('synthetic.pdf', data, 'application/pdf')})
                    analysis = scenario.call('POST', base + '/documents/' + upload['id'] + '/analyze',
                        json={'field_keys': ['length'], 'record_candidates': True, 'context': {
                            'asset_id': 'Synthetic लंबाई ଓଡ଼ିଆ', 'measurement_type': 'length', 'period': 'test'}})
                    assert 'synthetic@example.invalid' not in str(analysis)
                    assert '[REDACTED:email]' in str(analysis)
                    observation = next(o for o in scenario.call('GET', base + '/observations')
                                       if o['id'] == analysis['candidates'][0]['observation_id'])
                    scenario.call('POST', base + '/confirmations', key='private-confirm', json={
                        'observation_id': observation['id'], 'expected_revision': observation['revision'],
                        'decision': 'confirm'})
                    def duplicate(key):
                        return scenario.call('POST', base + '/text', key=key, expected=202, json={
                            'text': 'Synthetic length recheck', 'field_keys': ['length'],
                            'purpose': 'human_correction'})['id']
                    with ThreadPoolExecutor(max_workers=3) as pool:
                        ids = list(pool.map(duplicate, ['same', 'same', 'alias']))
                    assert ids[0] == ids[1] and ids[0] != ids[2]
                    scenario.call('GET', base + '/evidence/' + upload['id'], 'other-worker', expected=404)
                saved = begin(client, settings, before_submit=before_submit, exercise_race=True)
                base = '/sessions/' + saved['session']
                saved['history'] = s.call('GET', base + '/observations')
                saved['report_snapshot'] = s.call('GET', '/reports/' + saved['report'], 'expert')
                assert 'synthetic@example.invalid' not in str(saved['report_snapshot'])
                assert 'synthetic@example.invalid' not in str(s.call('GET', '/reports/' + saved['report'] + '/audit', 'expert'))
                (Path(root) / 'state.json').write_text(json.dumps(saved), encoding='utf-8')
            else:
                saved = json.loads((Path(root) / 'state.json').read_text(encoding='utf-8'))
                base = '/sessions/' + saved['session']
                assert s.call('GET', base + '/observations') == saved['history']
                assert s.call('GET', '/reports/' + saved['report'], 'expert') == saved['report_snapshot']
                s.call('GET', base, 'other-worker', expected=404)
                result = finish(client, settings, saved)
                assert result['versions'] == 2 and result['final_outcome'] == 'reviewed'
    finally:
        engine.dispose()


@pytest.mark.skipif(not os.getenv('PRAMAAN_TEST_POSTGRES_BIN'),
                    reason='Requires explicitly selected local PostgreSQL binaries')
def test_privacy_persistence_across_process_restart():
    binaries = Path(os.environ['PRAMAAN_TEST_POSTGRES_BIN']).resolve()
    suffix = '.exe' if os.name == 'nt' else ''
    initdb, pg_ctl = (binaries / (name + suffix) for name in ('initdb', 'pg_ctl'))
    assert initdb.is_file() and pg_ctl.is_file()
    def run(args):
        subprocess.run([str(arg) for arg in args], check=True, timeout=90,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory(prefix='pramaan-privacy-') as tmp:
        root = Path(tmp)
        data = root / 'cluster'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        run([initdb, '-D', data, '-U', 'pramaan_test', '--auth=trust', '--locale=C', '--encoding=UTF8'])
        run([pg_ctl, '-D', data, '-l', root / 'postgres.log', '-o', f'-h 127.0.0.1 -p {port}', '-w', 'start'])
        try:
            url = f'postgresql+psycopg://pramaan_test@127.0.0.1:{port}/postgres'
            engine = create_engine(url, hide_parameters=True)
            try:
                with engine.begin() as connection:
                    connection.execute(CreateSchema('pramaan'))
                    Base.metadata.create_all(connection)
                    for name, uid in MOCK_USERS.items():
                        role = {'other-worker': 'worker', 'other-supervisor': 'supervisor'}.get(name, name)
                        connection.execute(insert(ProfileRow).values(id=uid, role=role))
                    t = rectangle()
                    connection.execute(insert(TemplateRow).values(id=t.id, version=t.version, name=t.name,
                        simulated=True, approved=False, fields=t.fields, rules=t.rules, actions=t.actions))
            finally:
                engine.dispose()
            env = os.environ.copy()
            env.update(PRAMAAN_PRIVACY_FIXTURE_URL=url, PYTHONPATH=os.pathsep.join([str(ROOT / 'backend'), str(ROOT)]),
                       APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
                       AI_MODE='mock', ENABLE_PAID_LLM='false', ENABLE_LIVE_LLM='false',
                       ENABLE_LIVE_SPEECH='false', ENABLE_LIVE_VISION='false', ENABLE_FUTURE_AGI='false',
                       ENABLE_FREEMODEL='false')
            for stage in ('begin', 'resume'):
                result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', stage, tmp],
                                        env=env, cwd=ROOT, capture_output=True, text=True, timeout=90)
                assert result.returncode == 0, f'Isolated {stage} worker failed: {result.stderr[-3000:]}'
        finally:
            run([pg_ctl, '-D', data, '-m', 'fast', '-w', 'stop'])


if __name__ == '__main__' and len(sys.argv) == 4 and sys.argv[1] == '--worker':
    run_worker(sys.argv[2], sys.argv[3])
