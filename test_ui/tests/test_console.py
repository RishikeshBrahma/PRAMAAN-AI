import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from streamlit.testing.v1 import AppTest

UI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UI))
from api_client import AuthSession, ConsoleClient, ConsoleError, resource_id, trusted_url

SID = '00000000-0000-0000-0000-000000000010'
OID = '00000000-0000-0000-0000-000000000011'
EID = '00000000-0000-0000-0000-000000000012'
OBS = '00000000-0000-0000-0000-000000000013'


class ClientTests(unittest.TestCase):
    def test_auth_refresh_and_private_errors(self):
        seen = []

        def respond(request):
            seen.append(request)
            if request.url.path.endswith('/token'):
                return httpx.Response(200, json={'access_token': 'synthetic-access', 'refresh_token': 'synthetic-refresh'})
            return httpx.Response(403, json={'message': 'synthetic-secret-marker'})

        client = ConsoleClient('http://127.0.0.1:8000/api/v1', 'https://example.test', 'publishable-test',
                               transport=httpx.MockTransport(respond))
        auth = client.sign_in('test@example.test', 'synthetic-password')
        self.assertNotIn('synthetic-access', repr(auth))
        self.assertEqual(client.refresh(auth).access_token, 'synthetic-access')
        with self.assertRaises(ConsoleError) as error:
            client.api('GET', '/me', auth)
        self.assertNotIn('synthetic-secret-marker', str(error.exception))
        self.assertEqual(seen[-1].headers['Authorization'], 'Bearer synthetic-access')
        self.assertIn('grant_type=refresh_token', str(seen[1].url))

    def test_url_and_id_validation(self):
        for url in ('http://example.test', 'https://user:pass@example.test', 'https://example.test/?token=x'):
            with self.assertRaises(ConsoleError):
                trusted_url(url, allow_local=True)
        self.assertEqual(resource_id(SID), SID)
        with self.assertRaises(ConsoleError):
            resource_id('../unsafe')


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.role = 'worker'

        def api(method, path, auth=None, key=None, **kwargs):
            self.calls.append((method, path, key, kwargs))
            if path == '/me':
                return {'role': self.role, 'id': OID}
            if path == '/provider-diagnostics':
                return {'future_agi': 'disabled', 'providers': [], 'recent': []}
            if path == '/templates':
                return [{'id': EID, 'name': 'Synthetic', 'simulated': True}]
            if path == '/work-orders':
                return [{'id': OID, 'site': 'Synthetic site', 'status': 'created'}] if method == 'GET' else {'id': OID}
            if path.endswith('/assign'):
                return {'id': OID, 'status': 'assigned'}
            if path == '/work-orders/my':
                return [{'id': OID, 'site': 'Synthetic site', 'status': 'assigned'}]
            if path.endswith('/start'):
                return {'id': SID}
            if path.endswith('/workflow'):
                return {'id': SID, 'outcome': 'interrupted', 'error_code': 'user_interrupted', 'result': None}
            if path.endswith('/reports/preview'):
                return {'id': EID, 'session_id': SID, 'version': 1, 'status': 'preview',
                        'session': {'revision': 2}, 'evidence': []}
            if path.endswith('/submit'):
                return {'id': EID, 'session_id': SID, 'version': 1, 'status': 'submitted'}
            if path == '/reviews/queue':
                return [{'id': EID, 'session_id': SID, 'version': 1}]
            if path.endswith('/reports'):
                return [{'id': EID, 'session_id': SID, 'version': 1, 'review': None}]
            if path == '/reports/' + EID + '/review':
                return {'id': OBS, 'outcome': 'reviewed'}
            if path.endswith('/text'):
                return {'id': EID}
            if path.endswith('/text/extract'):
                return {'suggestions': [{'observation': {'field_key': 'length', 'raw_value': 12, 'unit': 'm',
                    'sources': [{'evidence_id': EID, 'modality': 'text'}]}, 'needs_confirmation': True,
                    'question': 'Confirm length: 12 m.'}], 'clarifications': []}
            if path.endswith('/quality'):
                return {'status': 'acceptable', 'signals': ['image_sharpness_measured']}
            if '/documents/' in path and path.endswith('/status'):
                return {'processing_status': 'validated'}
            if '/documents/' in path and path.endswith('/analyze'):
                return {'pages': [{'page_number': 1, 'status': 'embedded', 'spans': []}],
                        'candidates': [], 'missing_fields': ['length'], 'ambiguous_fields': [],
                        'recommendations': []}
            if path.endswith('/analyze'):
                return {'source_id': EID, 'quality': {'status': 'acceptable'}, 'ocr_status': 'completed',
                        'spans': [], 'candidates': [], 'recommendations': [], 'provider': None}
            if path.endswith('/evidence'):
                return {'id': EID}
            if path.endswith('/observations'):
                return [{'id': OBS, 'field_key': 'sample_note', 'revision': 1, 'status': 'unconfirmed'}] if method == 'GET' else {'id': OBS, 'field_key': 'length', 'revision': 1}
            if path.endswith('/confirmations'):
                return {'id': SID, 'status': 'ready_for_review'}
            if path.endswith('/next-action'):
                return None
            if path.endswith('/evidence-graph'):
                return {'nodes': [{'id': 'field:sample_note', 'kind': 'canonical'}], 'edges': []}
            if path == '/sessions/' + SID:
                return {'id': SID, 'status': 'needs_evidence', 'completed': 0, 'required': 1, 'revision': 2,
                        'issues': [{'code': 'contradiction', 'field_key': 'sample_note'}]}
            raise AssertionError('Unexpected test request: ' + path)

        self.patch = patch.object(ConsoleClient, 'api', side_effect=api)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.signin = patch.object(ConsoleClient, 'sign_in', return_value=AuthSession('synthetic-access', 'synthetic-refresh'))
        self.signin.start()
        self.addCleanup(self.signin.stop)

    def test_worker_workflow(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        self.assertFalse(at.exception)
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['profile']['role'], 'worker')
        next(b for b in at.button if b.label == 'Start or resume session').click().run()
        self.assertEqual(at.session_state['active_session'], SID)
        at.radio[0].set_value('Evidence capture').run()
        self.assertFalse(at.exception)
        at.file_uploader[0].upload('synthetic.png', b'synthetic-file')
        next(b for b in at.form_submit_button if b.label == 'Upload evidence').click().run()
        self.assertFalse(at.exception)
        at.text_area[0].set_value('Synthetic note')
        next(b for b in at.form_submit_button if b.label == 'Save text evidence').click().run()
        self.assertFalse(at.exception)
        self.assertIn(EID, at.session_state['uploads'])
        values = {'Template field key': 'sample_note', 'Value': 'Synthetic note', 'Source evidence UUID': EID}
        for widget in at.text_input:
            if widget.label in values:
                widget.set_value(values[widget.label])
        next(b for b in at.form_submit_button if b.label == 'Record candidate').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/observations') and method == 'POST' for method, path, _, _ in self.calls))
        at.radio[0].set_value('Workflow and graph').run()
        self.assertFalse(at.exception)
        self.assertTrue(at.warning)
        next(b for b in at.form_submit_button if b.label == 'Submit decision').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/confirmations') and key for _, path, key, _ in self.calls))
        next(w for w in at.selectbox if w.label == 'Decision').set_value('correct')
        next(w for w in at.text_input if w.label == 'Corrected value').set_value('Synthetic correction')
        next(w for w in at.text_input if w.label == 'Reason for correction').set_value('Synthetic reason')
        next(b for b in at.form_submit_button if b.label == 'Submit decision').click().run()
        self.assertFalse(at.exception)
        decisions = [kwargs['json'] for _, path, _, kwargs in self.calls if path.endswith('/confirmations')]
        self.assertEqual(decisions[-1]['corrected_value'], 'Synthetic correction')
        self.assertEqual(decisions[-1]['reason'], 'Synthetic reason')
        at.radio[0].set_value('Provider diagnostics').run()
        self.assertFalse(at.exception)
        self.assertTrue(at.dataframe)
        next(b for b in at.button if b.label == 'Sign out').click().run()
        self.assertIsNone(at.session_state['auth'])

    def test_document_analysis_requires_submission(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        next(b for b in at.button if b.label == 'Start or resume session').click().run()
        at.radio[0].set_value('Document testing').run()
        next(w for w in at.text_input if w.label == 'Document evidence UUID').set_value(EID).run()
        self.assertFalse(any('/documents/' in path and method == 'POST' for method, path, _, _ in self.calls))
        next(w for w in at.text_input if w.label == 'Required field keys, comma separated').set_value('length')
        next(b for b in at.form_submit_button if b.label == 'Analyze document').click().run()
        self.assertFalse(at.exception)
        posts = [kwargs['json'] for method, path, _, kwargs in self.calls
                 if '/documents/' in path and method == 'POST']
        self.assertEqual(posts[0]['field_keys'], ['length'])
        self.assertFalse(posts[0]['allow_external'])

    def test_stateful_workflow_requires_explicit_submission(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        next(b for b in at.button if b.label == 'Start or resume session').click().run()
        at.radio[0].set_value('Stateful workflow').run()
        self.assertFalse(at.exception)
        self.assertFalse(any(path.endswith('/workflow') for _, path, _, _ in self.calls))
        next(w for w in at.selectbox if w.label == 'Workflow event').set_value('interrupt').run()
        next(b for b in at.form_submit_button if b.label == 'Run workflow event').click().run()
        self.assertFalse(at.exception)
        posts = [(key, kwargs['json']) for _, path, key, kwargs in self.calls if path.endswith('/workflow')]
        self.assertEqual(len(posts), 1)
        self.assertTrue(posts[0][0])
        self.assertEqual(posts[0][1], {'kind': 'interrupt'})

    def test_dossier_worker_and_expert_controls(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        next(b for b in at.button if b.label == 'Start or resume session').click().run()
        at.radio[0].set_value('Dossiers and review').run()
        next(b for b in at.button if b.label == 'Preview dossier').click().run()
        next(b for b in at.form_submit_button if b.label == 'Submit dossier').click().run()
        self.assertTrue(at.error)
        next(w for w in at.checkbox if 'explicitly submit this dossier' in w.label).check()
        next(b for b in at.form_submit_button if b.label == 'Submit dossier').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/submit') for _, path, _, _ in self.calls))
        next(b for b in at.button if b.label == 'Sign out').click().run()
        self.role = 'expert'
        at.text_input[0].set_value('expert@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        at.radio[0].set_value('Dossiers and review').run()
        next(b for b in at.button if b.label == 'Load assigned review queue').click().run()
        next(b for b in at.button if b.label == 'Open assigned session').click().run()
        next(b for b in at.button if b.label == 'Load dossier history').click().run()
        next(w for w in at.text_area if w.label == 'Review remarks JSON').set_value('[{"text":"Synthetic review"}]')
        next(w for w in at.checkbox if 'explicitly submit this human review' in w.label).check()
        next(b for b in at.form_submit_button if b.label == 'Submit expert review').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/review') for _, path, _, _ in self.calls))

    def test_supervisor_assignment(self):
        self.role = 'supervisor'
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('supervisor@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        next(w for w in at.text_input if w.label == 'Site').set_value('Synthetic site')
        next(b for b in at.form_submit_button if b.label == 'Create work order').click().run()
        self.assertFalse(at.exception)
        next(w for w in at.text_input if w.label == 'Worker profile UUID').set_value(OID)
        next(b for b in at.form_submit_button if b.label == 'Assign worker').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/assign') and key for _, path, key, _ in self.calls))

    def test_admin_backend_diagnostics(self):
        self.role = 'admin'
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('admin@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        at.radio[0].set_value('Provider diagnostics').run()
        next(b for b in at.button if b.label == 'Inspect backend diagnostics').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(method == 'GET' and path == '/provider-diagnostics'
                            for method, path, _, _ in self.calls))

    def test_speech_console_is_idle_until_submitted(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        at.radio[0].set_value('Speech testing').run()
        next(w for w in at.text_input if w.label == 'Session UUID').set_value(SID).run()
        self.assertFalse(at.exception)
        self.assertTrue(any(b.label == 'Save and transcribe recording' and b.disabled for b in at.button))
        self.assertFalse(any('/speech/' in path for _, path, _, _ in self.calls))

    def test_typed_fallback_and_targeted_confirmation(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        at.radio[0].set_value('Speech testing').run()
        next(w for w in at.text_input if w.label == 'Session UUID').set_value(SID).run()
        next(w for w in at.text_area if w.label == 'Typed input fallback').set_value('Synthetic length is 12 m.')
        next(b for b in at.form_submit_button if b.label == 'Save typed input').click().run()
        next(w for w in at.text_input if w.label == 'Template field keys, separated by commas').set_value('length')
        next(w for w in at.checkbox if 'language model' in w.label).check().run()
        next(b for b in at.button if b.label == 'Extract reviewable suggestions').click().run()
        next(b for b in at.button if b.label == 'Record unconfirmed candidate').click().run()
        next(b for b in at.form_submit_button if b.label == 'Submit speech confirmation').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/text/extract') for _, path, _, _ in self.calls))
        self.assertTrue(any(path.endswith('/confirmations') for _, path, _, _ in self.calls))

    def test_token_login_failure_does_not_establish_session(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        with patch.object(ConsoleClient, 'api', side_effect=ConsoleError('Service returned HTTP 401.', 401)):
            at.text_input[2].set_value('synthetic-invalid-token')
            at.form_submit_button[1].click().run()
        self.assertFalse(at.exception)
        self.assertTrue(at.error)
        self.assertIsNone(at.session_state['auth'])

    def test_image_analysis_requires_submission(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        at.radio[0].set_value('Image testing').run()
        next(w for w in at.text_input if w.label == 'Session UUID').set_value(SID).run()
        next(w for w in at.text_input if w.label == 'Image evidence UUID').set_value(EID).run()
        self.assertFalse(any(path.endswith('/analyze') for _, path, _, _ in self.calls))
        next(w for w in at.text_input if w.label == 'Template field keys, comma separated').set_value('length')
        next(b for b in at.form_submit_button if b.label == 'Analyze image').click().run()
        self.assertFalse(at.exception)
        request = next(kwargs for _, path, _, kwargs in self.calls if path.endswith('/analyze'))
        self.assertFalse(request['json']['allow_external'])

    def test_multimodal_console_context_and_review(self):
        at = AppTest.from_file(str(UI / 'app.py'), default_timeout=15).run()
        at.text_input[0].set_value('worker@example.test')
        at.text_input[1].set_value('synthetic-password')
        at.form_submit_button[0].click().run()
        next(b for b in at.button if b.label == 'Start or resume session').click().run()
        at.radio[0].set_value('Image testing').run()
        next(w for w in at.text_input if w.label == 'Image evidence UUID').set_value(EID).run()
        values = {'Template field keys, comma separated': 'length', 'Image asset ID': 'synthetic-box',
                  'Image measurement type': 'length', 'Image measurement period': 'test'}
        for widget in at.text_input:
            if widget.label in values:
                widget.set_value(values[widget.label])
        next(b for b in at.form_submit_button if b.label == 'Analyze image').click().run()
        self.assertFalse(at.exception)
        image = next(kwargs['json'] for _, path, _, kwargs in self.calls if '/images/' in path and path.endswith('/analyze'))
        self.assertEqual(image['context']['asset_id'], 'synthetic-box')
        at.radio[0].set_value('Document testing').run()
        next(w for w in at.text_input if w.label == 'Document evidence UUID').set_value(EID).run()
        next(w for w in at.text_input if w.label == 'Required field keys, comma separated').set_value('length')
        next(b for b in at.form_submit_button if b.label == 'Analyze document').click().run()
        self.assertFalse(at.exception)
        at.radio[0].set_value('Workflow and graph').run()
        self.assertFalse(at.exception)
        self.assertTrue(any(path.endswith('/evidence-graph') for _, path, _, _ in self.calls))
        self.assertTrue(any(path.endswith('/next-action') for _, path, _, _ in self.calls))


if __name__ == '__main__':
    unittest.main()
