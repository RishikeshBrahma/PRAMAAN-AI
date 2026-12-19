"""Local-only HTTP smoke test. Starts an isolated in-memory API; never calls providers."""
import os
from pathlib import Path
import secrets
import socket
import statistics
import subprocess
import sys
import time
from uuid import uuid4

import httpx
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'test_ui')]
from app.core.security import issue_mock_token
from app.repositories.mock import MOCK_TEMPLATE_ID, MOCK_USERS
from api_client import AuthSession, ConsoleClient, ConsoleError


def main():
    secret = secrets.token_urlsafe(48)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    env.update(APP_ENV='test', PERSISTENCE_MODE='memory', AUTH_MODE='mock', AI_MODE='mock',
               ENABLE_PAID_LLM='false', MOCK_JWT_SECRET=secret,
               MOCK_JWT_ISSUER='pramaan-local', MOCK_JWT_AUDIENCE='pramaan-api')
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    process = subprocess.Popen(
        [sys.executable, '-m', 'uvicorn', 'app.main:app', '--app-dir', str(ROOT / 'backend'),
         '--host', '127.0.0.1', '--port', str(port), '--no-access-log'],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    base = f'http://127.0.0.1:{port}/api/v1'
    timings = []
    try:
        deadline = time.monotonic() + 30
        with httpx.Client(trust_env=False, timeout=1) as probe:
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    if probe.get(base + '/health').status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError('Local API did not become ready.')
        client = ConsoleClient(base)

        def auth(role):
            return AuthSession(issue_mock_token(MOCK_USERS[role], secret, 'pramaan-local', 'pramaan-api'))

        def request(method, path, user=None, key=None, **kwargs):
            start = time.perf_counter()
            try:
                return client.api(method, path, user, key, **kwargs)
            finally:
                timings.append((time.perf_counter() - start) * 1000)

        supervisor, worker, other = auth('supervisor'), auth('worker'), auth('other-worker')
        key = lambda: str(uuid4())
        assert request('GET', '/ready')['status'] == 'ready'
        assert request('GET', '/me', worker)['role'] == 'worker'
        body = {'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Synthetic smoke site', 'priority': 'low'}
        create_key = key()
        order = request('POST', '/work-orders', supervisor, create_key, json=body)
        assert request('POST', '/work-orders', supervisor, create_key, json=body)['id'] == order['id']
        request('POST', f"/work-orders/{order['id']}/assign", supervisor, key(),
                json={'worker_id': str(MOCK_USERS['worker'])})
        session = request('POST', f"/work-orders/{order['id']}/start", worker, key())['id']
        request('GET', '/work-orders/my', worker)
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((40, 60), 'Synthetic smoke fixture')
            pdf_data = pdf.tobytes()
        evidence = request('POST', f'/sessions/{session}/evidence', worker, key(),
                           data={'modality': 'document'},
                           files={'file': ('synthetic.pdf', pdf_data, 'application/pdf')})
        note = request('POST', f'/sessions/{session}/text', worker, key(), json={'text': 'Synthetic note'})
        observation = request('POST', f'/sessions/{session}/observations', worker, key(), json={
            'field_key': 'sample_note', 'raw_value': 'Synthetic note',
            'sources': [{'evidence_id': note['id'], 'modality': 'text'}]})
        second_note = request('POST', f'/sessions/{session}/text', worker, key(),
                              json={'text': 'Different synthetic note'})
        second = request('POST', f'/sessions/{session}/observations', worker, key(), json={
            'field_key': 'sample_note', 'raw_value': 'Different synthetic note',
            'sources': [{'evidence_id': second_note['id'], 'modality': 'text'}]})
        conflicting = request('GET', f'/sessions/{session}', worker)
        assert any(issue['code'] == 'contradiction' for issue in conflicting['issues'])
        graph = request('GET', f'/sessions/{session}/evidence-graph', worker)
        assert any(edge['kind'] == 'conflicts' for edge in graph['edges'])
        state = request('POST', f'/sessions/{session}/confirmations', worker, key(), json={
            'observation_id': second['id'], 'expected_revision': second['revision'], 'decision': 'confirm'})
        assert state['completed'] >= 1
        assert request('GET', f'/sessions/{session}/evidence-graph', worker)['nodes']
        request('GET', f'/sessions/{session}/next-action', worker)
        request('GET', f'/sessions/{session}/observations', worker)
        request('GET', f'/sessions/{session}/evidence/{evidence["id"]}', worker)
        try:
            request('GET', f'/sessions/{session}', other)
        except ConsoleError as error:
            assert error.status in (403, 404)
        else:
            raise AssertionError('Unassigned worker accessed the session.')
        print(f'Local HTTP checks passed: {len(timings)} requests; latency ms '
              f'median={statistics.median(timings):.1f}, max={max(timings):.1f}.')
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == '__main__':
    main()
