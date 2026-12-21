from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
import pymupdf

from evaluation.dossier_scenario import begin, finish
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario


def test_complete_review_rework_and_exports(tmp_path):
    path = tmp_path / 'dossier.pdf'
    with TestClient(fixture_app()) as client:
        saved = begin(client, fixture_settings())
        result = finish(client, fixture_settings(), saved, path)
        assert result['versions'] == 2
    with pymupdf.open(path) as pdf:
        text = '\n'.join(page.get_text() for page in pdf)
        assert len(pdf) > 1 and 'Source-linked observations' in text
        assert 'Page 1' in text and 'Authority limitations' in text


def test_report_authorization_staleness_and_concurrent_review(monkeypatch):
    with TestClient(fixture_app()) as client:
        s = Scenario(client, fixture_settings())
        saved = begin(client, fixture_settings())
        rid, base = saved['report'], '/sessions/' + saved['session']
        report = s.call('GET', '/reports/' + rid, 'expert')
        state = s.call('GET', base)
        body = {'expected_revision': 1, 'expected_session_revision': state['revision'],
                'outcome': 'reviewed', 'remarks': [{'text': 'Synthetic review', 'evidence_ids': [saved['evidence']]}]}
        s.call('GET', '/reports/' + rid, 'other-worker', expected=404)
        s.call('GET', '/reports/' + rid + '/pdf', 'other-supervisor', expected=404)
        s.call('POST', '/reports/' + rid + '/review', 'worker', 'wrong-role', expected=403, json=body)
        s.call('POST', '/reports/' + rid + '/review', 'expert', 'stale', expected=409,
               json={**body, 'expected_session_revision': state['revision'] - 1})
        s.call('POST', '/reports/' + rid + '/review', 'expert', 'bad-source', expected=422,
               json={**body, 'remarks': [{'text': 'Invalid', 'evidence_ids': ['00000000-0000-0000-0000-000000000099']}]})
        s.call('POST', base + '/text', key='after-submit', expected=409, json={'text': 'Synthetic'})
        from app.reports import render
        original = render._register_fonts
        monkeypatch.setattr(render, '_register_fonts', lambda: (_ for _ in ()).throw(RuntimeError()))
        s.call('GET', '/reports/' + rid + '/pdf', 'expert', expected=503)
        monkeypatch.setattr(render, '_register_fonts', original)
        from app.core.security import issue_mock_token
        from evaluation.multimodal_scenario import SECRET
        from app.repositories.mock import MOCK_USERS
        settings = fixture_settings()
        token = issue_mock_token(MOCK_USERS['expert'], SECRET, settings.mock_jwt_issuer, settings.mock_jwt_audience)
        headers = {'Authorization': 'Bearer ' + token}
        assert client.get('/api/v1/reports/' + rid + '/pdf', headers=headers).status_code == 200
        def submit(key):
            return client.post('/api/v1/reports/' + rid + '/review',
                               headers={**headers, 'Idempotency-Key': key}, json=body).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(submit, ['concurrent-a', 'concurrent-b'])) == [201, 409]
        assert s.call('GET', '/reports/' + rid, 'expert')['observations'] == report['observations']


def test_unresolved_requires_explicit_escalation():
    from app.repositories.mock import MOCK_USERS
    from app.task_packs.simulated.rectangle import RECTANGLE_ID
    with TestClient(fixture_app()) as client:
        s = Scenario(client, fixture_settings())
        order = s.call('POST', '/work-orders', 'supervisor', 'o', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'})
        oid = order['id']
        s.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'a', json={'worker_id': str(MOCK_USERS['worker'])})
        s.call('POST', f'/work-orders/{oid}/reviewer', 'supervisor', 'r', json={'reviewer_id': str(MOCK_USERS['expert'])})
        session = s.call('POST', f'/work-orders/{oid}/start', key='start')
        base = '/sessions/' + session['id']
        preview = s.call('GET', base + '/reports/preview')
        assert not preview['complete'] and preview['unresolved']
        s.call('POST', base + '/submit', key='no', expected=409,
               json={'expected_revision': session['revision'], 'allow_unresolved': True})
        escalated = s.call('POST', base + '/workflow', key='esc', json={'kind': 'escalate',
            'expected_revision': session['revision'], 'reason': 'outside_authority'})
        revision = escalated['session']['revision']
        s.call('POST', base + '/submit', key='not-explicit', expected=409,
               json={'expected_revision': revision, 'allow_unresolved': False})
        report = s.call('POST', base + '/submit', key='escalated', expected=201,
                        json={'expected_revision': revision, 'allow_unresolved': True})
        assert not report['complete'] and report['unresolved']


def test_evidence_upload_invalidates_preview():
    def upload_after_preview(s, base, preview):
        s.call('POST', base + '/text', key='new-evidence', expected=202, json={'text': 'Synthetic additional evidence', 'field_keys': ['length'], 'purpose': 'human_correction'})
        s.call('POST', base + '/submit', key='stale-preview', expected=409, json={
            'expected_revision': preview['session']['revision'], 'allow_unresolved': False})
    with TestClient(fixture_app()) as client:
        saved = begin(client, fixture_settings(), before_submit=upload_after_preview)
        assert saved['revision'] == 1


def test_dossier_preserves_multimodal_provenance():
    from evaluation.multimodal_scenario import Scenario
    with TestClient(fixture_app()) as client:
        s = Scenario(client, fixture_settings())
        saved = s.begin()
        base = '/sessions/' + saved['session']
        session = s.call('GET', base)
        escalated = s.call('POST', base + '/workflow', key='escalate', json={
            'kind': 'escalate', 'expected_revision': session['revision'], 'reason': 'unresolved_evidence'})
        report = s.call('POST', base + '/submit', key='submit', expected=201, json={
            'expected_revision': escalated['session']['revision'], 'allow_unresolved': True})
        observation = next(o for o in report['observations'] if o['id'] == saved['doc_observation'])
        assert observation['provenance']['page_number'] == 1
        assert observation['sources'][0]['evidence_id'] == saved['document']
        assert any(e['id'] == saved['document'] for e in report['evidence'])
        assert any(i.startswith('length:') for i in report['unresolved'])
        assert 'object_key' not in str(report) and 'storage/v1' not in str(report)
        audio = next(source['evidence_id'] for obs in report['observations']
                     for source in obs['sources'] if source['modality'] == 'audio')
        s.call('POST', base + '/speech/transcriptions/' + audio, key='late-transcription', expected=409,
               json={'consent': True, 'language': 'unknown'})
        assert s.call('GET', base + '/evidence/' + saved['document'] + '/original', 'other-worker', expected=404)['code']
