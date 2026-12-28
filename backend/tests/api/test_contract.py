from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from app.repositories.mock import MOCK_TEMPLATE_ID, MOCK_USERS

CONTRACT_PATH = Path(__file__).resolve().parents[3] / 'PRAMAAN_Codex_Implementation_Pack/contracts/openapi.yaml'
CONTRACT = yaml.safe_load(CONTRACT_PATH.read_text(encoding='utf-8-sig'))
IMPLEMENTED = {
    '/sessions/{session_id}/workflow': ['post'],
    '/health': ['get'], '/provider-diagnostics': ['get'], '/me': ['get'], '/templates': ['get'],
    '/work-orders': ['get', 'post'], '/work-orders/my': ['get'],
    '/work-orders/{order_id}/assign': ['post'], '/work-orders/{order_id}/start': ['post'],
    '/sessions/{session_id}': ['get'],
    '/sessions/{session_id}/trace': ['get'],
    '/sessions/{session_id}/evidence': ['post'], '/sessions/{session_id}/text': ['post'],
    '/sessions/{session_id}/evidence/{evidence_id}': ['get'],
    '/sessions/{session_id}/observations': ['get', 'post'],
    '/sessions/{session_id}/evidence-graph': ['get'],
    '/sessions/{session_id}/next-action': ['get'],
    '/sessions/{session_id}/confirmations': ['post'],
}


def test_workflow_contract_discriminator_and_response(client):
    generated = client.get('/openapi.json').json()
    expected = CONTRACT['paths']['/sessions/{session_id}/workflow']['post']
    actual = generated['paths']['/api/v1/sessions/{session_id}/workflow']['post']
    def body(operation):
        return operation['requestBody']['content']['application/json']['schema']
    assert body(actual)['discriminator'] == body(expected)['discriminator']
    for name in ['WorkflowResult', 'WorkflowResume', 'WorkflowTranscribe', 'WorkflowSpeech',
                 'WorkflowText', 'WorkflowImage', 'WorkflowDocument', 'WorkflowRecord',
                 'WorkflowConfirm', 'WorkflowEscalate', 'WorkflowInterrupt']:
        assert generated['components']['schemas'][name] == CONTRACT['components']['schemas'][name]


def test_report_contract_and_payloads():
    from fastapi.testclient import TestClient
    from evaluation.dossier_scenario import begin, finish
    from evaluation.multimodal_readiness import fixture_app, fixture_settings
    from evaluation.multimodal_scenario import Scenario

    with TestClient(fixture_app()) as client:
        generated = client.get('/openapi.json').json()
        for path, methods in CONTRACT['paths'].items():
            for method, expected in methods.items():
                if not isinstance(expected, dict):
                    continue
                if expected.get('operationId') not in {'previewReport', 'submitReport', 'listReportRevisions',
                    'expertReviewQueue', 'getReport', 'reportAudit', 'reportHTML', 'downloadPDF',
                    'reviewReport', 'getOriginalEvidence'}:
                    continue
                actual = generated['paths']['/api/v1' + path][method]
                assert actual['operationId'] == expected['operationId']
                assert actual.get('security', []) == expected.get('security', [])
                assert {(p['name'], p['in']) for p in actual.get('parameters', []) if p['required']} == {
                    (p['name'], p['in']) for p in expected.get('parameters', []) if p['required']}
        saved = begin(client, fixture_settings())
        s = Scenario(client, fixture_settings())
        validate_payload('Report', s.call('GET', '/reports/' + saved['report'], 'expert'))
        finish(client, fixture_settings(), saved)
        report = s.call('GET', '/reports/' + saved['report'], 'expert')
        validate_payload('Report', report)
        validate_payload('ReviewResult', report['review'])
        for audit in s.call('GET', '/reports/' + saved['report'] + '/audit', 'expert'):
            validate_payload('AuditReference', audit)


def validate_payload(schema_name, payload):
    schema = {'$ref': f'#/components/schemas/{schema_name}', 'components': CONTRACT['components']}
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(payload)


def shape(schema):
    """Compare the contract's value types while allowing optional fields to be omitted."""
    if 'anyOf' in schema:
        return sorted((shape(item) for item in schema['anyOf'] if item.get('type') != 'null'), key=str)
    types = schema.get('type', [])
    if isinstance(types, str):
        types = [types]
    types = sorted(t for t in types if t != 'null')
    return (tuple(types), schema.get('format'), tuple(schema.get('enum', [])), schema.get('$ref'))


def test_generated_openapi_matches_implemented_contract(client):
    generated = client.get('/openapi.json').json()
    for path, methods in IMPLEMENTED.items():
        for method in methods:
            expected = CONTRACT['paths'][path][method]
            actual = generated['paths']['/api/v1' + path][method]
            assert actual['operationId'] == expected['operationId']
            assert set(expected['responses']) <= set(actual['responses'])
            assert actual.get('security', []) == expected.get('security', CONTRACT.get('security', []))
            expected_headers = {p['name'].lower() for p in expected.get('parameters', []) if p['in'] == 'header' and p['required']}
            actual_headers = {p['name'].lower() for p in actual.get('parameters', []) if p['in'] == 'header' and p['required']}
            assert actual_headers == expected_headers
    for name in ['Health', 'Profile', 'Template', 'CreateOrder', 'Assign', 'Order', 'Session', 'Action', 'Evidence',
                 'TextEvidence', 'RuntimeSessionTrace', 'RuntimeTraceSpan']:
        expected = CONTRACT['components']['schemas'][name]
        actual = generated['components']['schemas'][name]
        assert set(actual['properties']) == set(expected['properties'])
        assert set(actual.get('required', [])) == set(expected.get('required', []))
        for field in expected['properties']:
            actual_shape = shape(actual['properties'][field])
            expected_shape = shape(expected['properties'][field])
            if isinstance(actual_shape, list):
                actual_shape = actual_shape[0]
            if isinstance(expected_shape, list):
                expected_shape = expected_shape[0]
            assert actual_shape == expected_shape, f'{name}.{field}'


def test_mock_responses_validate_against_contract(client, headers):
    validate_payload('Health', client.get('/api/v1/health').json())
    validate_payload('DiagnosticsReport', client.get('/api/v1/provider-diagnostics', headers=headers('admin')).json())
    validate_payload('Error', client.get('/api/v1/me').json())
    validate_payload('Profile', client.get('/api/v1/me', headers=headers('worker')).json())
    for template in client.get('/api/v1/templates', headers=headers('supervisor')).json():
        validate_payload('Template', template)
    order = client.post('/api/v1/work-orders', headers=headers('supervisor', 'create'),
                        json={'template_id': str(MOCK_TEMPLATE_ID), 'site': 'Synthetic', 'priority': 'low'}).json()
    validate_payload('Order', order)
    assigned = client.post(f"/api/v1/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
                           json={'worker_id': str(MOCK_USERS['worker'])}).json()
    validate_payload('Order', assigned)
    session = client.post(f"/api/v1/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
    validate_payload('Session', session)
    evidence = client.post(f"/api/v1/sessions/{session['id']}/text", headers=headers('worker', 'text'), json={'text': 'Synthetic note'}).json()
    validate_payload('Evidence', evidence)
    path = f"/api/v1/sessions/{session['id']}"
    candidate = {'field_key': 'sample_note', 'raw_value': 'Synthetic note',
                 'sources': [{'evidence_id': evidence['id'], 'modality': 'text'}]}
    validate_payload('ObservationInput', candidate)
    observation = client.post(path + '/observations', headers=headers('worker', 'candidate'), json=candidate).json()
    validate_payload('Observation', observation)
    validate_payload('Graph', client.get(path + '/evidence-graph', headers=headers('worker')).json())
    confirmation = {'observation_id': observation['id'], 'expected_revision': 1, 'decision': 'confirm'}
    validate_payload('Confirmation', confirmation)
    confirmed = client.post(path + '/confirmations', headers=headers('worker', 'confirm'), json=confirmation).json()
    validate_payload('Session', confirmed)
    response = client.post(path + '/workflow', headers=headers('worker', 'escalate'), json={
        'kind': 'escalate', 'expected_revision': confirmed['revision'], 'reason': 'outside_authority'})
    assert response.status_code == 200
    validate_payload('WorkflowResult', response.json())


def test_speech_operations_match_contract(client):
    generated = client.get('/openapi.json').json()
    for path, method in (
        ('/sessions/{session_id}/text/extract', 'post'),
        ('/sessions/{session_id}/speech/transcriptions/{audio_id}', 'post'),
        ('/sessions/{session_id}/speech/transcripts/{transcript_id}', 'get'),
        ('/sessions/{session_id}/speech/extract', 'post'),
        ('/sessions/{session_id}/speech/synthesize', 'post'),
    ):
        expected = CONTRACT['paths'][path][method]
        actual = generated['paths']['/api/v1' + path][method]
        assert actual['operationId'] == expected['operationId']
        assert actual.get('security', []) == expected.get('security', CONTRACT['security'])
        assert {(p['name'], p['in']) for p in actual.get('parameters', []) if p['required']} == {
            (p['name'], p['in']) for p in expected.get('parameters', []) if p['required']}


def test_image_operations_match_contract(client):
    generated = client.get('/openapi.json').json()
    for path, method in (
        ('/sessions/{session_id}/images/{image_id}/quality', 'get'),
        ('/sessions/{session_id}/images/{image_id}/analyze', 'post'),
    ):
        expected = CONTRACT['paths'][path][method]
        actual = generated['paths']['/api/v1' + path][method]
        assert actual['operationId'] == expected['operationId']
        assert actual.get('security', []) == expected.get('security', CONTRACT['security'])
        assert {(p['name'], p['in']) for p in actual.get('parameters', []) if p['required']} == {
            (p['name'], p['in']) for p in expected.get('parameters', []) if p['required']}


def test_document_operations_match_contract(client):
    generated = client.get('/openapi.json').json()
    for path, method in (
        ('/work-orders/{order_id}/reviewer', 'post'),
        ('/sessions/{session_id}/documents/{document_id}/status', 'get'),
        ('/sessions/{session_id}/documents/{document_id}/original', 'get'),
        ('/sessions/{session_id}/documents/{document_id}/analyze', 'post'),
    ):
        expected = CONTRACT['paths'][path][method]
        actual = generated['paths']['/api/v1' + path][method]
        assert actual['operationId'] == expected['operationId']
        assert actual.get('security', []) == expected.get('security', CONTRACT['security'])
        assert {(p['name'], p['in']) for p in actual.get('parameters', []) if p['required']} == {
            (p['name'], p['in']) for p in expected.get('parameters', []) if p['required']}
    for name in ('DocumentOptions', 'DocumentAnalysis', 'DocumentCandidate', 'PageResult', 'PageSpan', 'PageRegion'):
        assert set(generated['components']['schemas'][name]['properties']) == set(
            CONTRACT['components']['schemas'][name]['properties'])
