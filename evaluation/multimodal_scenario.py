"""Synthetic field task using the public API. No real speech or AI inference."""
import base64
import io
import math
import statistics
import struct
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import cv2
import numpy as np
import pymupdf

from app.ai.providers.router import AdapterResult, Registration
from app.ai.providers.health import Scope
from app.ai.vision.ocr import OCRSpan
from app.core.security import issue_mock_token
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID

SECRET = 'synthetic-test-only-signing-key-never-for-deployment'


def wav_fixture(*, silent=False):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as audio:
        audio.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        audio.writeframes(b''.join(struct.pack('<h', 0 if silent else int(5000 * math.sin(i * .1))) for i in range(3200)))
    return stream.getvalue()


def image_fixture():
    image = np.full((180, 600), 245, dtype=np.uint8)
    cv2.putText(image, 'length: 13 m', (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, 10, 4)
    return cv2.imencode('.png', image)[1].tobytes()


def pdf_fixture():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), 'length: 12 m')
        return doc.tobytes()


class SyntheticAdapter:
    is_mock = True

    def __init__(self, capability, failure=None):
        self.capability, self.failure, self.calls = capability, failure, 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.failure:
            raise self.failure
        if self.capability == 'stt':
            return AdapterResult({'transcript': 'Synthetic लंबाई is 1200 cm.', 'language_code': 'hi-IN'})
        if self.capability == 'tts':
            return AdapterResult({'audio_b64': base64.b64encode(wav_fixture()).decode()})
        source = request.content.sources[0]
        field, value, unit = ('width', 5, 'm') if 'width' in source.text else ('length', 1200, 'cm')
        return AdapterResult({'candidates': [{'field_key': field, 'value': value, 'unit': unit,
            'source_id': str(source.id), 'locator': source.locator, 'uncertain': True}]}, (source.id,))


class SyntheticOCR:
    model = 'synthetic-fixture-ocr'

    def extract(self, data, dimensions):
        return [OCRSpan(text='length: 13 m')]


def registrations():
    return tuple(Registration(Scope(provider, 'synthetic-model', capability), SyntheticAdapter(capability),
                              billing='free')
                 for provider, capability in [('sarvam', 'stt'), ('sarvam', 'tts'), ('groq', 'text')])


class Scenario:
    def __init__(self, client, settings):
        self.client, self.settings = client, settings
        self.timings = []
        self.checks = []
        self.extractions = []
        self.conflicts = []
        self.mandatory = []

    def call(self, method, path, role='worker', key=None, expected=200, **kwargs):
        token = issue_mock_token(MOCK_USERS[role], SECRET, self.settings.mock_jwt_issuer,
                                 self.settings.mock_jwt_audience)
        headers = {'Authorization': 'Bearer ' + token}
        if key:
            headers['Idempotency-Key'] = key
        start = time.perf_counter()
        response = self.client.request(method, '/api/v1' + path, headers=headers, **kwargs)
        self.timings.append((time.perf_counter() - start) * 1000)
        assert response.status_code == expected, f'{method} {path}: {response.status_code}'
        return response.json()

    def check(self, condition, name):
        self.checks.append((name, bool(condition)))
        assert condition, name

    def extraction(self, label, actual, expected):
        self.extractions.append((label, actual == expected))
        self.check(actual == expected, label + ' extraction')

    def validation(self, base, expected_conflict, expected_missing):
        state = self.call('GET', base)
        conflict = any(i['code'] == 'contradiction' for i in state['issues'])
        missing = {i['field_key'] for i in state['issues'] if i['code'] == 'missing'}
        self.conflicts.append((expected_conflict, conflict))
        self.mandatory.append((sorted(expected_missing), sorted(missing)))
        self.check(conflict == expected_conflict, 'conflict classification')
        self.check(missing == set(expected_missing), 'mandatory missing fields')

    def begin(self):
        order = self.call('POST', '/work-orders', 'supervisor', 'create', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic rectangle', 'priority': 'low'})
        oid = order['id']
        self.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign', json={'worker_id': str(MOCK_USERS['worker'])})
        self.call('POST', f'/work-orders/{oid}/reviewer', 'supervisor', 'reviewer', json={'reviewer_id': str(MOCK_USERS['expert'])})
        session = self.call('POST', f'/work-orders/{oid}/start', key='start')
        sid = session['id']
        base = f'/sessions/{sid}'
        self.check(session['next_action']['field_key'] == 'length', 'initial mandatory action')
        # Initial sessions have no evaluation issues until the first observation.

        def action():
            return self.call('GET', base + '/next-action')

        def upload(kind, data, key, mime):
            return self.call('POST', base + '/evidence', key=key, expected=202,
                data={'modality': kind, 'field_keys': 'width' if key == 'silent-audio' else 'length',
                      'purpose': 'human_correction' if key in {'image', 'image-duplicate', 'unreadable', 'pdf'} else 'task_evidence'}, files={'file': ('synthetic', data, mime)})['id']

        def record(observation, key):
            return self.call('POST', base + '/observations', key=key, expected=201, json=observation)

        def confirm(obs, key):
            return self.call('POST', base + '/confirmations', key=key,
                json={'observation_id': obs['id'], 'expected_revision': obs['revision'], 'decision': 'confirm'})

        context = {'asset_id': 'synthetic-rectangle', 'measurement_type': 'length', 'period': 'test'}
        audio = upload('audio', wav_fixture(), 'audio', 'audio/wav')
        self.check(action()['field_key'] == 'length', 'upload alone does not complete field')
        transcript = self.call('POST', base + '/speech/transcriptions/' + audio, key='transcribe',
                               json={'consent': True, 'language': 'unknown', 'codemix': True})
        self.check('लंबाई' in transcript['text'], 'scripted code-mixed transcript retained')
        suggestion = self.call('POST', base + '/speech/extract', json={
            'transcript_id': transcript['id'], 'field_keys': ['length'], 'consent': True})['suggestions'][0]
        self.check(suggestion['needs_confirmation'], 'numeric speech confirmation')
        observation = record({**suggestion['observation'], 'context': context}, 'voice-observation')
        self.extraction('voice', observation['normalized_value'], 12)
        self.check(observation['normalized_value'] == 12 and len(observation['sources']) == 2, 'voice normalization and provenance')
        self.check(action()['type'] == 'confirm', 'voice confirmation action')
        confirm(observation, 'confirm-voice')
        self.validation(base, False, ['width'])
        self.check(action()['field_key'] == 'width', 'mandatory width remains')
        silent = upload('audio', wav_fixture(silent=True), 'silent-audio', 'audio/wav')
        self.call('POST', base + '/speech/transcriptions/' + silent, key='silent-transcribe', expected=422,
                  json={'consent': True, 'language': 'unknown'})
        self.check(action()['field_key'] == 'width', 'poor audio leaves mandatory action')

        image = upload('image', image_fixture(), 'image', 'image/png')
        self.check(action()['field_key'] == 'width', 'image upload alone preserves next action')
        analysis = self.call('POST', base + '/images/' + image + '/analyze', json={
            'field_keys': ['length'], 'context': context, 'record_candidates': True})
        self.check(analysis['candidates'][0]['normalized_value'] == 13, 'image fixture extraction')
        self.extraction('image', analysis['candidates'][0]['normalized_value'], 13)
        self.validation(base, True, ['width'])
        self.check(action()['field_key'] == 'length', 'image conflict action')
        duplicate = upload('image', image_fixture(), 'image-duplicate', 'image/png')
        quality = self.call('GET', base + '/images/' + duplicate + '/quality')
        self.check(quality['duplicate_of'] == image, 'duplicate image identified')
        self.check(action()['field_key'] == 'length', 'duplicate upload preserves unresolved action')
        replay = self.call('POST', base + '/images/' + duplicate + '/analyze', json={
            'field_keys': ['length'], 'context': context, 'record_candidates': True})
        self.check(replay['id'] == analysis['id'], 'duplicate analysis reused')
        bad = upload('image', b'\x89PNG\r\n\x1a\ncorrupt', 'unreadable', 'image/png')
        self.call('POST', base + '/images/' + bad + '/analyze', expected=422, json={'field_keys': ['length']})
        self.check(action()['field_key'] == 'length', 'unreadable evidence does not resolve conflict')
        document = upload('document', pdf_fixture(), 'pdf', 'application/pdf')
        self.check(action()['field_key'] == 'length', 'PDF upload preserves unresolved action')
        doc = self.call('POST', base + '/documents/' + document + '/analyze', json={
            'field_keys': ['length'], 'context': context, 'record_candidates': True})
        self.check(doc['candidates'][0]['normalized_value'] == 12 and
                   doc['candidates'][0]['provenance']['page_number'] == 1, 'PDF provenance')
        self.extraction('document', doc['candidates'][0]['normalized_value'], 12)
        self.validation(base, True, ['width'])
        self.check(any(i['code'] == 'contradiction' for i in self.call('GET', base)['issues']), 'cross-modal conflict')
        self.call('GET', base, 'other-worker', expected=404)
        self.call('GET', base, 'other-supervisor', expected=404)
        self.call('GET', base, 'supervisor')
        self.call('GET', base, 'expert')
        self.call('POST', base + '/confirmations', 'expert', key='forbidden', expected=403,
                  json={'observation_id': observation['id'], 'expected_revision': 2, 'decision': 'confirm'})
        return {'session': sid, 'order': oid, 'document': document, 'doc_observation': doc['candidates'][0]['observation_id'],
                'history_count': len(self.call('GET', base + '/observations'))}

    def resume(self, saved):
        base = '/sessions/' + saved['session']
        history = self.call('GET', base + '/observations')
        self.check(len(history) == saved['history_count'], 'history restored after restart')
        self.check(any(i['code'] == 'contradiction' for i in self.call('GET', base)['issues']), 'conflict restored')
        self.call('GET', base + '/documents/' + saved['document'] + '/status', 'expert')
        response = self.client.get('/api/v1' + base + '/documents/' + saved['document'] + '/original',
            headers={'Authorization': 'Bearer ' + issue_mock_token(MOCK_USERS['expert'], SECRET,
                self.settings.mock_jwt_issuer, self.settings.mock_jwt_audience)})
        self.check(response.status_code == 200 and response.content.startswith(b'%PDF-'), 'original restored')
        obs = next(o for o in history if o['id'] == saved['doc_observation'])
        payload = {'observation_id': obs['id'], 'expected_revision': obs['revision'], 'decision': 'confirm'}
        self.call('POST', base + '/confirmations', key='confirm-document', json=payload)
        self.call('POST', base + '/confirmations', key='confirm-document', json=payload)
        self.validation(base, False, ['width'])
        text = self.call('POST', base + '/text', key='typed', expected=202, json={'text': 'Synthetic width is 5 m.', 'field_keys': ['width']})
        self.check(self.call('GET', base + '/next-action')['field_key'] == 'width', 'typed upload preserves next action')
        suggestion = self.call('POST', base + '/text/extract', json={
            'evidence_id': text['id'], 'field_keys': ['width'], 'consent': True})['suggestions'][0]
        self.extraction('typed', suggestion['observation']['raw_value'], 5)
        def upload(key):
            return self.call('POST', base + '/text', key=key, expected=202,
                             json={'text': 'Synthetic concurrent evidence.', 'field_keys': ['width']})['id']
        with ThreadPoolExecutor(max_workers=4) as pool:
            uploads = list(pool.map(upload, ['concurrent-a', 'concurrent-a', 'concurrent-b', 'concurrent-c']))
        self.check(len(set(uploads)) == 3 and uploads[0] == uploads[1], 'concurrent evidence idempotency')
        self.check(self.call('GET', base + '/next-action')['field_key'] == 'width',
                   'concurrent evidence preserves next action')
        body = {**suggestion['observation'], 'context': {
            'asset_id': 'synthetic-rectangle', 'measurement_type': 'width', 'period': 'test'}}
        def submit(_):
            return self.call('POST', base + '/observations', key='same-width', expected=201, json=body)
        with ThreadPoolExecutor(max_workers=4) as pool:
            observations = list(pool.map(submit, range(4)))
        self.check(len({o['id'] for o in observations}) == 1, 'concurrent idempotency')
        width = observations[0]
        self.call('POST', base + '/confirmations', key='confirm-width', json={
            'observation_id': width['id'], 'expected_revision': width['revision'], 'decision': 'confirm'})
        state = self.call('GET', base)
        graph = self.call('GET', base + '/evidence-graph')
        self.check(state['completed'] == state['required'] == 2 and state.get('next_action') is None, 'workflow complete')
        self.check(any(n['kind'] == 'derived' and n['value'] == 60 for n in graph['nodes']), 'derived area')
        self.validation(base, False, [])
        self.check(len(self.call('GET', base + '/observations')) == saved['history_count'] + 3,
                   'immutable history and replay')
        self.check({o['id'] for o in history} <= {o['id'] for o in self.call('GET', base + '/observations')},
                   'original revisions retained')
        def concurrent_record(key):
            return self.call('POST', base + '/observations', key=key, expected=201, json={
                'field_key': 'length', 'raw_value': 12, 'unit': 'm',
                'context': obs['context'], 'sources': obs['sources']})
        with ThreadPoolExecutor(max_workers=2) as pool:
            revisions = list(pool.map(concurrent_record, ['parallel-length-a', 'parallel-length-b']))
        self.check(len({o['revision'] for o in revisions}) == 2, 'concurrent revisions serialized')
        return state

    def metrics(self):
        diagnostics = self.call('GET', '/provider-diagnostics', 'admin')
        attempts = [attempt for run in diagnostics['recent'] for attempt in run['attempts']]
        times = sorted(self.timings)
        tp = sum(expected and actual for expected, actual in self.conflicts)
        fp = sum(not expected and actual for expected, actual in self.conflicts)
        fn = sum(expected and not actual for expected, actual in self.conflicts)
        return {'requests': len(times), 'median_ms': round(statistics.median(times), 2) if times else 0,
                'p95_ms': round(times[math.ceil(.95 * len(times))-1], 2) if times else 0,
                'mock_provider_attempts': len(attempts),
                'extraction': {'correct': sum(ok for _, ok in self.extractions), 'total': len(self.extractions)},
                'contradiction': {'tp': tp, 'fp': fp, 'fn': fn, 'tn': len(self.conflicts)-tp-fp-fn},
                'mandatory': {'correct': sum(a == b for a, b in self.mandatory), 'total': len(self.mandatory)},
                'checks_passed': sum(ok for _, ok in self.checks), 'checks': self.checks}
