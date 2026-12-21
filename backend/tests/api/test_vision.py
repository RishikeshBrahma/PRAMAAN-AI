import asyncio
import json
import os
from uuid import uuid4

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import Scope, Status
from app.ai.providers.router import AdapterResult, Registration, RouteRequest
from app.ai.vision.ocr import OCRSpan, TesseractOCR, parse_tsv
from app.ai.vision.providers import VisionAdapter, VisionExtraction, VisionInput, vision_registrations
from app.intelligence.quality import assess
from app.intelligence.schemas import FieldSpec, ImageRegion
from app.main import create_app
from app.repositories.mock import MOCK_USERS
from app.services.vision import local_candidates
from app.task_packs.simulated.rectangle import rectangle


def photo():
    image = np.full((180, 600), 245, dtype=np.uint8)
    cv2.putText(image, 'length: 13 m', (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, 10, 4)
    return cv2.imencode('.png', image)[1].tobytes()


def test_quality_and_ocr_parsing():
    data = photo()
    assert assess(data, 'image', max_bytes=len(data)).status == 'acceptable'
    assert assess(data, 'image', max_bytes=len(data)-1).status == 'poor'
    assert assess(data[:35], 'image', max_bytes=1000).status == 'poor'
    image = cv2.imdecode(np.frombuffer(data, np.uint8), 0)
    blur = cv2.imencode('.png', cv2.GaussianBlur(image, (51, 51), 20))[1].tobytes()
    assert 'image_blurred' in assess(blur, 'image', max_bytes=100000).signals
    dark = cv2.imencode('.png', (image // 16).astype(np.uint8))[1].tobytes()
    assert 'image_low_light' in assess(dark, 'image', max_bytes=100000).signals
    tsv = ('level\tpage_num\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n'
           '5\t1\t1\t1\t1\t10\t10\t40\t12\t90\tlength:\n'
           '5\t1\t1\t1\t1\t55\t10\t20\t12\t80\t13\n'
           '5\t1\t1\t1\t1\t80\t10\t10\t12\t95\tm\n')
    spans = parse_tsv(tsv, (600, 180))
    assert spans[0].region == ImageRegion(x=10, y=10, width=80, height=12)
    assert spans[0].confidence == pytest.approx(0.8833333)
    field = FieldSpec(key='length', kind='number', unit='m')
    assert list(local_candidates(spans, [field]))[0][1:3] == (13.0, 'm')
    for text in ('length: unknown', 'length: 13', 'length: 13 bananas', 'width: 13 m'):
        assert not list(local_candidates([OCRSpan(text=text)], [field]))


class FakeOCR:
    model = 'synthetic-ocr'
    def __init__(self):
        self.calls = 0
    def extract(self, data, dimensions):
        self.calls += 1
        return [OCRSpan(text='length: 13 m', region=ImageRegion(x=20, y=60, width=200, height=50), confidence=.9)]


def setup_session(client, headers):
    order = client.post('/api/v1/work-orders', headers=headers('supervisor', 'create'),
        json={'template_id': str(rectangle().id), 'site': 'Synthetic image test', 'priority': 'low'}).json()
    assert client.post(f"/api/v1/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
        json={'worker_id': str(MOCK_USERS['worker'])}).status_code == 200
    session = client.post(f"/api/v1/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
    return '/api/v1/sessions/' + session['id']


def upload(client, headers, path, key, data):
    return client.post(path + '/evidence', headers=headers('worker', key), data={'modality': 'image', 'field_keys': 'length'},
                       files={'file': ('synthetic.png', data, 'image/png')})


def test_image_workflow_duplicate_conflict_and_security(settings, headers):
    app = create_app(settings.model_copy(update={'enable_local_ocr': True}))
    ocr = FakeOCR()
    app.state.image_service.ocr = ocr
    with TestClient(app) as client:
        path = setup_session(client, headers)
        image = upload(client, headers, path, 'image', photo()).json()['id']
        duplicate = upload(client, headers, path, 'duplicate', photo()).json()['id']
        quality = client.get(path + f'/images/{duplicate}/quality', headers=headers('worker')).json()
        assert quality['duplicate_of'] == image
        assert client.get(path + f'/images/{image}/quality', headers=headers('other-worker')).status_code == 404
        context = {'asset_id': 'box', 'measurement_type': 'length', 'period': 'test'}
        audio = client.post(path + '/evidence', headers=headers('worker', 'audio'), data={'modality': 'audio', 'field_keys': 'length'},
            files={'file': ('synthetic.wav', b'RIFF0000WAVEsynthetic', 'audio/wav')}).json()['id']
        obs = client.post(path + '/observations', headers=headers('worker', 'audio-obs'), json={
            'field_key': 'length', 'raw_value': 12, 'unit': 'm', 'context': context,
            'sources': [{'evidence_id': audio, 'modality': 'audio'}]}).json()
        assert client.post(path + '/confirmations', headers=headers('worker', 'confirm'), json={
            'observation_id': obs['id'], 'expected_revision': 1, 'decision': 'confirm'}).status_code == 200
        body = {'field_keys': ['length'], 'context': context, 'record_candidates': True}
        endpoint = path + f'/images/{image}/analyze'
        assert client.post(endpoint, headers=headers('other-worker'), json=body).status_code == 404
        response = client.post(endpoint, headers=headers('worker'), json=body)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['candidates'][0]['normalized_value'] == 13
        assert result['candidates'][0]['observation_id']
        replay = client.post(path + f'/images/{duplicate}/analyze', headers=headers('worker'), json=body)
        assert replay.json() == result and ocr.calls == 1
        state = client.get(path, headers=headers('worker')).json()
        assert any(i['code'] == 'contradiction' for i in state['issues'])
        observations = client.get(path + '/observations', headers=headers('worker')).json()
        assert observations[-1]['status'] == 'unconfirmed'
        assert observations[-1]['provenance']['evidence_id'] == image
        assert observations[-1]['provenance']['region']['width'] == 200
        assert client.get(path + f'/evidence/{image}', headers=headers('worker')).status_code == 200


def test_failed_analysis_preserves_evidence(client, headers):
    path = setup_session(client, headers)
    image = upload(client, headers, path, 'bad', b'\x89PNG\r\n\x1a\ncorrupt').json()['id']
    response = client.post(path + f'/images/{image}/analyze', headers=headers('worker'),
                           json={'field_keys': ['length'], 'allow_external': True})
    assert response.status_code == 422
    assert client.get(path + f'/evidence/{image}', headers=headers('worker')).status_code == 200


def test_oversized_upload_rejected(settings, headers):
    with TestClient(create_app(settings.model_copy(update={'max_upload_bytes': 100}))) as client:
        path = setup_session(client, headers)
        assert upload(client, headers, path, 'oversized', photo()).status_code == 413


@pytest.mark.parametrize('provider,model', [('gemini', 'gemini-3.5-flash-lite'),
    ('openai', 'gpt-4o-mini'), ('groq', 'qwen/qwen3.8-27b')])
def test_vision_rest_validation(provider, model):
    eid = uuid4()
    calls = []
    payload = {'candidates': [{'field_key': 'length', 'value': 13, 'unit': 'm',
                               'source_id': str(eid), 'uncertain': True}]}
    def handle(request):
        calls.append(request)
        body = json.loads(request.content)
        assert 'responseJsonSchema' in body['generationConfig'] if provider == 'gemini' else body['response_format']['json_schema']['strict']
        raw = json.dumps(payload)
        if provider == 'gemini':
            return httpx.Response(200, json={'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': raw}]}}]})
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': raw}}]})
    adapter = VisionAdapter(provider, model, SecretStr('synthetic'), transport=httpx.MockTransport(handle))
    request = RouteRequest(uuid4(), 'vision', VisionInput(eid, photo(), 'image/png', ('length',)), (eid,), True)
    result = asyncio.run(adapter.execute(request, VisionExtraction))
    assert result.source_ids == (eid,) and len(calls) == 1
    payload['candidates'][0]['source_id'] = str(uuid4())
    with pytest.raises(AdapterFailure, match='Provider request failed'):
        asyncio.run(adapter.execute(request, VisionExtraction))


def test_unsupported_and_safe_defaults(settings):
    with pytest.raises(ValueError, match='Unsupported vision model'):
        VisionAdapter('groq', 'openai/gpt-oss-20b', SecretStr('synthetic'))
    assert vision_registrations(settings) == ()


class FakeVision:
    is_mock = True
    def __init__(self, failure=None):
        self.failure, self.calls = failure, 0
    async def execute(self, request, schema):
        self.calls += 1
        if self.failure:
            raise self.failure
        eid = request.source_ids[0]
        return AdapterResult({'candidates': [{'field_key': 'length', 'value': 13, 'unit': 'm',
                                              'source_id': str(eid), 'uncertain': True}]}, (eid,))


def test_quota_fallback_and_unavailable(settings, headers):
    first = FakeVision(AdapterFailure(status=429, code='quota_exhausted'))
    second = FakeVision()
    regs = (Registration(Scope('gemini', 'synthetic', 'vision'), first, billing='free'),
            Registration(Scope('openai', 'synthetic', 'vision'), second, billing='free'))
    app = create_app(settings, provider_registrations=regs)
    with TestClient(app) as client:
        path = setup_session(client, headers)
        image = upload(client, headers, path, 'image', photo()).json()['id']
        body = {'field_keys': ['length'], 'allow_external': True, 'max_external_calls': 2,
                'approved_models': [{'provider': 'gemini', 'model': 'synthetic'},
                                    {'provider': 'openai', 'model': 'synthetic'}]}
        response = client.post(path + f'/images/{image}/analyze', headers=headers('worker'), json=body)
        assert response.json()['provider'] == 'openai'
        assert first.calls == second.calls == 1
        replay = client.post(path + f'/images/{image}/analyze', headers=headers('worker'),
                             json={**body, 'record_candidates': True})
        assert replay.json()['candidates'][0]['observation_id']
        assert first.calls == second.calls == 1
        second.failure = AdapterFailure(status=429, code='quota_exhausted')
        # A different request scope exercises the registry after the first quota failure.
        response = client.post(path + f'/images/{image}/analyze', headers=headers('worker'),
                               json={**body, 'max_external_calls': 1})
        assert response.json()['candidates'] == []
        assert first.calls == 1 and second.calls == 2
        assert app.state.provider_router.registry.peek(Scope.provider_wide('gemini')).status == Status.QUOTA_EXHAUSTED
        assert client.get(path + f'/evidence/{image}', headers=headers('worker')).status_code == 200


def test_model_approval_budget_and_local_first(settings, headers):
    first = FakeVision(AdapterFailure(status=429, code='quota_exhausted'))
    second = FakeVision()
    regs = (Registration(Scope('gemini', 'synthetic', 'vision'), first, billing='free'),
            Registration(Scope('openai', 'synthetic', 'vision'), second, billing='paid'))
    app = create_app(settings.model_copy(update={'enable_local_ocr': True}), provider_registrations=regs)
    ocr = FakeOCR()
    app.state.image_service.ocr = ocr
    with TestClient(app) as client:
        path = setup_session(client, headers)
        image = upload(client, headers, path, 'image', photo()).json()['id']
        endpoint = path + f'/images/{image}/analyze'
        assert client.post(endpoint, headers=headers('worker'), json={
            'field_keys': ['length'], 'allow_external': True}).status_code == 422
        approval = [{'provider': 'gemini', 'model': 'synthetic'}, {'provider': 'openai', 'model': 'synthetic'}]
        response = client.post(endpoint, headers=headers('worker'), json={
            'field_keys': ['length'], 'allow_external': True, 'approved_models': approval})
        assert response.json()['candidates'] and first.calls == second.calls == 0
        app.state.image_service.settings = settings
        response = client.post(endpoint, headers=headers('worker'), json={
            'field_keys': ['length'], 'allow_external': True, 'approved_models': approval, 'max_external_calls': 1})
        assert response.json()['candidates'] == []
        assert first.calls == 1 and second.calls == 0
        response = client.post(endpoint, headers=headers('worker'), json={
            'field_keys': ['length'], 'allow_external': True, 'approved_models': approval, 'max_external_calls': 2})
        assert response.json()['candidates'] == []
        assert first.calls == 1 and second.calls == 0


@pytest.mark.skipif(os.getenv('RUN_LOCAL_OCR_TESTS') != '1', reason='Requires explicit local Tesseract opt-in')
def test_local_tesseract_synthetic_photo(settings):
    configured = settings.model_copy(update={'enable_local_ocr': True,
        'tesseract_executable': os.environ['TESSERACT_EXECUTABLE'],
        'tesseract_data_dir': os.environ['TESSERACT_DATA_DIR'], 'tesseract_languages': 'eng'})
    ocr = TesseractOCR(configured)
    spans = ocr.extract(photo(), (600, 180))
    field = FieldSpec(key='length', kind='number', unit='m')
    assert list(local_candidates(spans, [field]))[0][1:3] == (13.0, 'm')
    assert spans[0].region and spans[0].confidence is not None
