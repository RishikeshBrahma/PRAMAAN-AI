import os

import cv2
import numpy as np
import pymupdf
import pytest
from fastapi.testclient import TestClient
from uuid import uuid4

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import Scope
from app.ai.providers.router import AdapterResult, Registration
from app.ai.vision.ocr import OCRSpan
from app.intelligence.schemas import ImageRegion
from app.main import create_app
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import rectangle


def pdf_bytes(pages=('length: 13 m',), scanned=False, hybrid=False, encrypted=False):
    with pymupdf.open() as doc:
        for text in pages:
            page = doc.new_page(width=400, height=250)
            if scanned or hybrid:
                with pymupdf.open() as image_doc:
                    image_page = image_doc.new_page(width=400, height=250)
                    image_page.insert_text((30, 120), text, fontsize=22)
                    image = image_page.get_pixmap().tobytes('png')
                page.insert_image(page.rect, stream=image)
                if hybrid:
                    page.insert_text((20, 25), 'Synthetic header', fontsize=10)
            else:
                page.insert_text((30, 80), text, fontsize=16)
        if encrypted:
            return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw='synthetic-owner',
                               user_pw='synthetic-password')
        return doc.tobytes()


class FakeOCR:
    model = 'synthetic-ocr'
    def __init__(self):
        self.calls = 0
    def extract(self, data, dimensions):
        self.calls += 1
        return [OCRSpan(text='length: 13 m', region=ImageRegion(x=10, y=20, width=100, height=20), confidence=.8)]


def session(client, headers):
    order = client.post('/api/v1/work-orders', headers=headers('supervisor', 'create'),
        json={'template_id': str(rectangle().id), 'site': 'Synthetic document test', 'priority': 'low'}).json()
    oid = order['id']
    assert client.post(f'/api/v1/work-orders/{oid}/assign', headers=headers('supervisor', 'assign'),
        json={'worker_id': str(MOCK_USERS['worker'])}).status_code == 200
    sid = client.post(f'/api/v1/work-orders/{oid}/start', headers=headers('worker', 'start')).json()['id']
    return f'/api/v1/sessions/{sid}', oid


def upload(client, headers, base, data, key='pdf', mime='application/pdf', purpose='task_evidence'):
    return client.post(base + '/evidence', headers=headers('worker', key), data={'modality': 'document', 'field_keys': 'length', 'purpose': purpose},
                       files={'file': ('synthetic.pdf', data, mime)})


def test_embedded_duplicate_provenance_and_access(client, headers):
    base, order = session(client, headers)
    data = pdf_bytes()
    first = upload(client, headers, base, data)
    assert first.status_code == 202, first.text
    eid = first.json()['id']
    duplicate = upload(client, headers, base, data, 'duplicate').json()['id']
    path = base + '/documents/' + eid
    assert client.get(path + '/status', headers=headers('worker')).json()['processing_status'] == 'validated'
    body = {'field_keys': ['length'], 'record_candidates': True}
    response = client.post(path + '/analyze', headers=headers('worker'), json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['pages'][0]['status'] == 'embedded'
    candidate = result['candidates'][0]
    assert candidate['normalized_value'] == 13 and candidate['provenance']['page_number'] == 1
    assert candidate['provenance']['page_region'] and candidate['observation_id']
    replay = client.post(base + '/documents/' + duplicate + '/analyze', headers=headers('worker'), json=body)
    assert replay.json() == result
    assert client.get(path + '/status', headers=headers('worker')).json()['processing_status'] == 'completed'
    assert client.get(path + '/original', headers=headers('other-worker')).status_code == 404
    assert client.get(path + '/original', headers=headers('expert')).status_code == 404
    assigned = client.post(f'/api/v1/work-orders/{order}/reviewer', headers=headers('supervisor', 'reviewer'),
                           json={'reviewer_id': str(MOCK_USERS['expert'])})
    assert assigned.status_code == 200
    assert client.get(path + '/original', headers=headers('expert')).content == data
    assert client.get(path + '/status', headers=headers('expert')).json()['processing_status'] == 'completed'
    assert client.post(path + '/analyze', headers=headers('expert'), json=body).status_code == 403
    invalid = {'field_key': 'length', 'raw_value': 13, 'unit': 'm',
               'sources': [{'evidence_id': eid, 'modality': 'document', 'locator': 'page:2'}]}
    assert client.post(base + '/observations', headers=headers('worker', 'bad-page'), json=invalid).status_code == 422


@pytest.mark.parametrize('hybrid', [False, True])
def test_scanned_and_hybrid_use_ocr(settings, headers, hybrid):
    app = create_app(settings.model_copy(update={'enable_local_ocr': True}))
    ocr = FakeOCR()
    app.state.document_service.ocr = ocr
    with TestClient(app) as client:
        base, _ = session(client, headers)
        eid = upload(client, headers, base, pdf_bytes(scanned=True, hybrid=hybrid)).json()['id']
        result = client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'),
                             json={'field_keys': ['length']}).json()
        assert ocr.calls == 1 and result['pages'][0]['status'] == 'ocr'
        assert result['candidates'][0]['provenance']['method'] == 'pdf_ocr'
        assert result['candidates'][0]['provenance']['ocr_confidence'] == .8


def test_invalid_encrypted_limits_and_missing(settings, headers):
    with TestClient(create_app(settings.model_copy(update={'pdf_max_pages': 1}))) as client:
        base, _ = session(client, headers)
        assert upload(client, headers, base, b'%PDF-1.7\ncorrupt', 'bad').status_code == 422
        assert upload(client, headers, base, pdf_bytes(encrypted=True), 'encrypted').json()['code'] == 'encrypted_pdf'
        assert upload(client, headers, base, pdf_bytes(('one', 'two')), 'long').json()['code'] == 'page_limit'
        assert upload(client, headers, base, pdf_bytes(), 'mime', 'text/plain').status_code == 415
        eid = upload(client, headers, base, pdf_bytes(scanned=True), 'scan').json()['id']
        result = client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'),
                             json={'field_keys': ['length']}).json()
        assert result['pages'][0]['status'] == 'needs_ocr' and result['missing_fields'] == ['length']
        assert client.get(base + '/documents/' + eid + '/original', headers=headers('worker')).status_code == 200
        assert client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'),
                           json={'field_keys': ['invented']}).status_code == 422


def test_ambiguous_values_are_not_selected(client, headers):
    base, _ = session(client, headers)
    eid = upload(client, headers, base, pdf_bytes(('length: 12 m', 'length: 13 m'))).json()['id']
    result = client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'),
                         json={'field_keys': ['length'], 'record_candidates': True}).json()
    assert result['ambiguous_fields'] == ['length'] and not result['candidates']


class FakeText:
    is_mock = True
    def __init__(self, failure=None, invalid=False):
        self.failure, self.invalid, self.calls = failure, invalid, 0
    async def execute(self, request, schema):
        self.calls += 1
        if self.failure:
            raise self.failure
        source = request.content.sources[0]
        return AdapterResult({'candidates': [{'field_key': 'length', 'value': 13, 'unit': 'm',
            'source_id': str(uuid4()) if self.invalid else str(source.id),
            'locator': source.locator, 'uncertain': True}]}, (source.id,))


def test_provider_fallback_and_consent(settings, headers):
    first = FakeText(AdapterFailure(status=429, code='quota_exhausted'))
    second = FakeText()
    regs = (Registration(Scope('groq', 'synthetic', 'text'), first, billing='free'),
            Registration(Scope('gemini', 'synthetic', 'text'), second, billing='free'))
    with TestClient(create_app(settings, provider_registrations=regs)) as client:
        base, _ = session(client, headers)
        eid = upload(client, headers, base, pdf_bytes(('Synthetic length is 13 meters',))).json()['id']
        endpoint = base + '/documents/' + eid + '/analyze'
        body = {'field_keys': ['length']}
        assert not client.post(endpoint, headers=headers('worker'), json=body).json()['candidates']
        assert first.calls == second.calls == 0
        body.update(allow_external=True, max_external_calls=2, approved_models=[
            {'provider': 'groq', 'model': 'synthetic'}, {'provider': 'gemini', 'model': 'synthetic'}])
        result = client.post(endpoint, headers=headers('worker'), json=body).json()
        assert result['provider'] == 'gemini' and first.calls == second.calls == 1
        replay = client.post(endpoint, headers=headers('worker'), json={**body, 'record_candidates': True}).json()
        assert replay['candidates'][0]['observation_id'] and second.calls == 1

def test_cross_modal_conflict_and_dependency_recalculation(client, headers):
    base, _ = session(client, headers)
    context = {'asset_id': 'synthetic-box', 'measurement_type': 'length', 'period': 'test'}
    audio = client.post(base + '/evidence', headers=headers('worker', 'audio'), data={'modality': 'audio', 'field_keys': ['length', 'width']},
        files={'file': ('synthetic.wav', b'RIFF0000WAVEsynthetic', 'audio/wav')}).json()['id']
    def record(field, value, source, modality, key, ctx=context):
        response = client.post(base + '/observations', headers=headers('worker', key), json={
            'field_key': field, 'raw_value': value, 'unit': 'm', 'context': ctx,
            'sources': [{'evidence_id': source, 'modality': modality}]})
        assert response.status_code == 201, response.text
        return response.json()
    def confirm(obs, key):
        response = client.post(base + '/confirmations', headers=headers('worker', key), json={
            'observation_id': obs['id'], 'expected_revision': obs['revision'], 'decision': 'confirm'})
        assert response.status_code == 200, response.text
    length = record('length', 12, audio, 'audio', 'spoken')
    confirm(length, 'confirm-length')
    width_context = {**context, 'measurement_type': 'width'}
    width = record('width', 5, audio, 'audio', 'width', width_context)
    confirm(width, 'confirm-width')
    image = np.full((180, 600), 245, dtype=np.uint8)
    cv2.putText(image, 'length: 12 m', (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 2, 10, 4)
    data = cv2.imencode('.png', image)[1].tobytes()
    image_id = client.post(base + '/evidence', headers=headers('worker', 'image'), data={'modality': 'image', 'field_keys': 'length', 'purpose': 'human_correction'},
                           files={'file': ('synthetic.png', data, 'image/png')}).json()['id']
    record('length', 12, image_id, 'image', 'image-observation')
    eid = upload(client, headers, base, pdf_bytes(), purpose='human_correction').json()['id']
    result = client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'),
        json={'field_keys': ['length'], 'context': context, 'record_candidates': True}).json()
    doc_obs = result['candidates'][0]['observation_id']
    state = client.get(base, headers=headers('worker')).json()
    assert any(i['code'] == 'contradiction' for i in state['issues'])
    graph = client.get(base + '/evidence-graph', headers=headers('worker')).json()
    assert any(e['kind'] == 'conflicts' for e in graph['edges'])
    assert not any(n['kind'] == 'derived' for n in graph['nodes'])
    observations = client.get(base + '/observations', headers=headers('worker')).json()
    selected = next(o for o in observations if o['id'] == doc_obs)
    confirm(selected, 'confirm-document')
    graph = client.get(base + '/evidence-graph', headers=headers('worker')).json()
    assert any(n['kind'] == 'derived' and n['value'] == 65 for n in graph['nodes'])
    assert len(client.get(base + '/observations', headers=headers('worker')).json()) == 7
    current = next(o for o in client.get(base + '/observations', headers=headers('worker')).json()
                   if o['field_key'] == 'length' and o['status'] == 'confirmed' and o['revision'] == selected['revision'] + 1)
    correction = client.post(base + '/confirmations', headers=headers('worker', 'correct-document'), json={
        'observation_id': current['id'], 'expected_revision': current['revision'],
        'decision': 'correct', 'corrected_value': 14, 'reason': 'Synthetic review'})
    assert correction.status_code == 200, correction.text
    graph = client.get(base + '/evidence-graph', headers=headers('worker')).json()
    assert not any(n['kind'] == 'derived' and n['value'] == 65 for n in graph['nodes'])
    assert any(n['kind'] == 'derived' and n['value'] == 70 for n in graph['nodes'])


def test_invalid_provider_source_and_reviewer_permissions(settings, headers):
    fake = FakeText(invalid=True)
    regs = (Registration(Scope('groq', 'synthetic', 'text'), fake, billing='free'),)
    with TestClient(create_app(settings, provider_registrations=regs)) as client:
        base, order = session(client, headers)
        eid = upload(client, headers, base, pdf_bytes(('Synthetic length is 13 meters',))).json()['id']
        body = {'field_keys': ['length'], 'allow_external': True,
                'approved_models': [{'provider': 'groq', 'model': 'synthetic'}]}
        assert client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'), json=body).status_code == 503
        assert client.get(base + '/documents/' + eid + '/original', headers=headers('worker')).status_code == 200
        url = f'/api/v1/work-orders/{order}/reviewer'
        assert client.post(url, headers=headers('other-supervisor', 'bad'), json={'reviewer_id': str(MOCK_USERS['expert'])}).status_code == 404
        assert client.post(url, headers=headers('supervisor', 'bad-role'), json={'reviewer_id': str(MOCK_USERS['worker'])}).status_code == 404


def test_oversized_document_and_incompatible_context(client, headers):
    base, _ = session(client, headers)
    # The existing upload limit is checked before PDF inspection.
    limit = client.app.state.settings.max_upload_bytes
    assert upload(client, headers, base, b'%PDF-' + b'x' * limit, 'oversized').status_code == 413
    for asset, value in [('synthetic-A', 12), ('synthetic-B', 13)]:
        data = pdf_bytes((f'length: {value} m',))
        eid = upload(client, headers, base, data, asset).json()['id']
        result = client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'),
            json={'field_keys': ['length'], 'record_candidates': True,
                  'context': {'asset_id': asset, 'measurement_type': 'length'}})
        assert result.status_code == 200
    state = client.get(base, headers=headers('worker')).json()
    assert not any(issue['code'] == 'contradiction' for issue in state['issues'])


def test_document_values_must_be_grounded_in_source():
    from app.services.documents import grounded_value

    assert grounded_value(13, 'm', 'Synthetic length is 13 meters')
    assert not grounded_value(13, 'm', 'Synthetic length is 13 ft')
    assert not grounded_value(13, 'm', 'Synthetic length is 113 m')
    assert not grounded_value('invented', None, 'Synthetic length is 13 m')


def test_external_document_payload_contains_only_selected_measurements(settings, headers, caplog):
    class InspectText(FakeText):
        async def execute(self, request, schema):
            self.sent = tuple(source.text for source in request.content.sources)
            return await super().execute(request, schema)

    adapter = InspectText()
    regs = (Registration(Scope('groq', 'synthetic', 'text'), adapter, billing='free'),)
    with TestClient(create_app(settings, provider_registrations=regs)) as client:
        base, _ = session(client, headers)
        marker = 'synthetic@example.invalid'
        eid = upload(client, headers, base, pdf_bytes(('Synthetic length is 13 meters', marker))).json()['id']
        result = client.post(base + '/documents/' + eid + '/analyze', headers=headers('worker'), json={
            'field_keys': ['length'], 'allow_external': True,
            'approved_models': [{'provider': 'groq', 'model': 'synthetic'}]})
        assert result.status_code == 200 and adapter.calls == 1
        assert adapter.sent == ('length is 13 meters',)
        assert marker not in result.text and marker not in caplog.text


@pytest.mark.skipif(os.getenv('RUN_LOCAL_OCR_TESTS') != '1', reason='Requires local Tesseract opt-in')
def test_real_local_pdf_ocr(settings):
    from app.ai.documents.pdf import extract_pages
    from app.ai.vision.ocr import TesseractOCR

    configured = settings.model_copy(update={
        'enable_local_ocr': True,
        'tesseract_executable': os.environ['TESSERACT_EXECUTABLE'],
        'tesseract_data_dir': os.environ['TESSERACT_DATA_DIR'],
        'tesseract_languages': 'eng',
    })
    pages = extract_pages(pdf_bytes(scanned=True), configured, TesseractOCR(configured))
    assert pages[0].status == 'ocr'
    assert any('13' in span.text and span.confidence is not None for span in pages[0].spans)
