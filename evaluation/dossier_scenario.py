"""Synthetic worker-to-expert dossier scenario using the public HTTP API."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from evaluation.multimodal_scenario import Scenario, SECRET
from app.core.security import issue_mock_token
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID


def begin(client, settings, before_submit=None, exercise_race=False):
    s = Scenario(client, settings)
    order = s.call('POST', '/work-orders', 'supervisor', 'd-order', expected=201,
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic dossier', 'priority': 'low'})
    oid = order['id']
    s.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'd-assign', json={'worker_id': str(MOCK_USERS['worker'])})
    s.call('POST', f'/work-orders/{oid}/reviewer', 'supervisor', 'd-reviewer', json={'reviewer_id': str(MOCK_USERS['expert'])})
    session = s.call('POST', f'/work-orders/{oid}/start', key='d-start')
    base = '/sessions/' + session['id']
    evidence = s.call('POST', base + '/text', key='d-text', expected=202,
                      json={'text': 'Synthetic measurement record. लंबाई 12 m. ଓଡ଼ିଆ ପରୀକ୍ଷା।', 'field_keys': ['length', 'width']})
    for field, value in [('length', 12), ('width', 5)]:
        obs = s.call('POST', base + '/observations', key='d-' + field, expected=201, json={
            'field_key': field, 'raw_value': value, 'unit': 'm',
            'context': {'asset_id': 'Synthetic लंबाई ଓଡ଼ିଆ', 'measurement_type': field, 'period': 'test'},
            'sources': [{'evidence_id': evidence['id'], 'modality': 'text'}]})
        s.call('POST', base + '/confirmations', key='d-confirm-' + field, json={
            'observation_id': obs['id'], 'expected_revision': obs['revision'], 'decision': 'confirm'})
    preview = s.call('GET', base + '/reports/preview')
    assert preview['complete'] and preview['snapshot']['rules'][0]['value'] == 60
    if before_submit:
        before_submit(s, base, preview)
        preview = s.call('GET', base + '/reports/preview')
    body = {'expected_revision': preview['session']['revision'], 'allow_unresolved': False}
    if exercise_race:
        token = issue_mock_token(MOCK_USERS['worker'], SECRET, settings.mock_jwt_issuer, settings.mock_jwt_audience)
        barrier = Barrier(2)
        def race(operation):
            barrier.wait(timeout=10)
            path = base + ('/submit' if operation == 'submit' else '/text')
            payload = body if operation == 'submit' else {'text': 'Synthetic concurrent evidence', 'field_keys': ['length'], 'purpose': 'human_correction'}
            return client.post('/api/v1' + path, json=payload, headers={
                'Authorization': 'Bearer ' + token, 'Idempotency-Key': 'd-submit-1' if operation == 'submit' else 'd-race-text'})
        with ThreadPoolExecutor(max_workers=2) as pool:
            submit_response, upload_response = list(pool.map(race, ['submit', 'upload']))
        assert (submit_response.status_code, upload_response.status_code) in {(201, 409), (409, 202)}
        if submit_response.status_code == 409:
            preview = s.call('GET', base + '/reports/preview')
            body['expected_revision'] = preview['session']['revision']
    report = s.call('POST', base + '/submit', key='d-submit-1', expected=201, json=body)
    assert s.call('POST', base + '/submit', key='d-submit-1', expected=201, json=body) == report
    return {'session': session['id'], 'report': report['id'], 'submit': body,
            'evidence': evidence['id'], 'revision': report['version']}


def finish(client, settings, saved, pdf_path=None):
    s = Scenario(client, settings)
    base = '/sessions/' + saved['session']
    rid = saved['report']
    original = s.call('GET', '/reports/' + rid, 'expert')
    assert original['version'] == 1 and original['review'] is None
    assert any(r['id'] == rid for r in s.call('GET', '/reviews/queue', 'expert'))
    observation = max((o for o in original['observations'] if o['field_key'] == 'length' and o['status'] == 'confirmed'),
                      key=lambda o: o['revision'])
    remarks = [{'text': 'Please recheck लंबाई / ଦୟାକରି ଯାଞ୍ଚ କରନ୍ତୁ. <script>alert(1)</script>',
                'observation_ids': [observation['id']], 'evidence_ids': [saved['evidence']]}]
    review = {'expected_revision': 1, 'expected_session_revision': s.call('GET', base)['revision'],
              'outcome': 'rework_requested', 'remarks': remarks}
    token = issue_mock_token(MOCK_USERS['expert'], SECRET, settings.mock_jwt_issuer, settings.mock_jwt_audience)
    def submit_review(key):
        response = client.post('/api/v1/reports/' + rid + '/review', json=review,
                              headers={'Authorization': 'Bearer ' + token, 'Idempotency-Key': key})
        return key, response
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(submit_review, ['d-rework-a', 'd-rework-b']))
    assert sorted(r.status_code for _, r in attempts) == [201, 409]
    key, response = next((key, r) for key, r in attempts if r.status_code == 201)
    result = response.json()
    assert s.call('POST', '/reports/' + rid + '/review', 'expert', key, expected=201, json=review) == result
    s.call('POST', base + '/confirmations', key='d-correct', json={
        'observation_id': observation['id'], 'expected_revision': observation['revision'],
        'decision': 'correct', 'corrected_value': 12, 'reason': 'Synthetic recheck'})
    preview = s.call('GET', base + '/reports/preview')
    assert preview['complete']
    second = s.call('POST', base + '/submit', key='d-submit-2', expected=201, json={
        'expected_revision': preview['session']['revision'], 'allow_unresolved': False})
    assert second['version'] == 2 and second['id'] != rid
    final = s.call('POST', '/reports/' + second['id'] + '/review', 'expert', 'd-final', expected=201, json={
        'expected_revision': 2, 'expected_session_revision': s.call('GET', base)['revision'],
        'outcome': 'reviewed', 'remarks': [{'text': 'Human review recorded. समीक्षा / ସମୀକ୍ଷା',
                                           'observation_ids': [observation['id']]}]})
    assert final['outcome'] == 'reviewed'
    history = s.call('GET', base + '/reports')
    assert len(history) == 2 and history[0]['observations'] == original['observations']
    assert history[0]['review']['outcome'] == 'rework_requested'
    assert history[1]['review']['outcome'] == 'reviewed'
    assert s.call('GET', base)['status'] == 'reviewed'
    token = issue_mock_token(MOCK_USERS['expert'], SECRET, settings.mock_jwt_issuer, settings.mock_jwt_audience)
    headers = {'Authorization': 'Bearer ' + token}
    immutable = client.get('/api/v1/reports/' + rid, params={'include_review': 'false'}, headers=headers)
    assert immutable.status_code == 200 and immutable.json() == original
    html = client.get('/api/v1/reports/' + rid + '/html', headers=headers)
    assert html.status_code == 200 and '<script>alert(1)</script>' not in html.text and '&lt;script&gt;' in html.text
    pdf = client.get('/api/v1/reports/' + second['id'] + '/pdf', headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    if pdf_path:
        Path(pdf_path).parent.mkdir(parents=True, exist_ok=True)
        Path(pdf_path).write_bytes(pdf.content)
    return {'versions': len(history), 'final_outcome': final['outcome'], 'pdf_bytes': len(pdf.content)}
