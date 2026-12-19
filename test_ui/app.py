"""Temporary Streamlit HTTP console for PRAMAAN AI."""
import hashlib
import json
import logging
from pathlib import Path
from uuid import uuid4

import streamlit as st

from api_client import AuthSession, ConsoleClient, ConsoleError, resource_id

for name in ('httpx', 'httpcore'):
    logging.getLogger(name).setLevel(logging.WARNING)

st.set_page_config(page_title='PRAMAAN testing console', layout='wide')
st.title('PRAMAAN testing console')
st.caption('Temporary backend client · synthetic or authorized test data only')

for key, default in {'auth': None, 'profile': None, 'active_session': '', 'uploads': {}, 'intent_keys': {}}.items():
    if key not in st.session_state:
        st.session_state[key] = default

client = ConsoleClient()


def connection_check():
    with st.expander('API connection'):
        if st.button('Check API health'):
            try:
                health = client.api('GET', '/health')
                ready = client.api('GET', '/ready')
                st.success(f"Health · {health['status']} | Readiness · {ready['status']} | AI · {health['mode']}")
            except ConsoleError as error:
                st.error(str(error))


def call(method, path, key=None, **kwargs):
    auth = st.session_state.auth
    try:
        return client.api(method, path, auth, key, **kwargs)
    except ConsoleError as error:
        if error.status != 401 or not auth or not auth.refresh_token:
            raise
        refreshed = client.refresh(auth)
        st.session_state.auth = refreshed
        return client.api(method, path, refreshed, key, **kwargs)


def intent(name, payload):
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    identity = name + ':' + digest
    if identity not in st.session_state.intent_keys:
        st.session_state.intent_keys[identity] = str(uuid4())
    return st.session_state.intent_keys[identity]


def establish(auth):
    profile = client.api('GET', '/me', auth)
    st.session_state.auth = auth
    st.session_state.profile = profile
    st.rerun()


def login():
    st.subheader('Sign in')
    st.write('Use a Supabase user account or paste a local test access token.')
    with st.form('login', clear_on_submit=True):
        email = st.text_input('Email')
        password = st.text_input('Password', type='password')
        if st.form_submit_button('Sign in'):
            establish(client.sign_in(email, password))
    with st.form('token_login', clear_on_submit=True):
        token = st.text_input('Access token', type='password')
        if st.form_submit_button('Use token'):
            if not token.strip():
                raise ConsoleError('Enter an access token.')
            establish(AuthSession(token.strip()))
    st.caption('Password sign-in requires the console’s Supabase URL and publishable key. Tokens stay in this session.')


def work():
    role = st.session_state.profile['role']
    st.subheader('Work assignment')
    templates = call('GET', '/templates')
    with st.expander('Inspect task templates'):
        st.json(templates)
    if role in ('admin', 'supervisor'):
        if templates:
            with st.form('create_order'):
                template = st.selectbox('Template', templates, format_func=lambda t: t['name'] + (' · synthetic' if t['simulated'] else ''))
                site = st.text_input('Site')
                priority = st.selectbox('Priority', ['low', 'medium', 'high'])
                if st.form_submit_button('Create work order'):
                    body = {'template_id': template['id'], 'site': site, 'priority': priority}
                    result = call('POST', '/work-orders', intent('create', body), json=body)
                    st.success('Work order created.')
                    st.code(result['id'], language=None)
            if st.button('Allow a new identical order'):
                st.session_state.intent_keys = {k: v for k, v in st.session_state.intent_keys.items() if not k.startswith('create:')}
        orders = call('GET', '/work-orders')
    elif role in ('worker', 'expert'):
        orders = call('GET', '/work-orders/my')
    else:
        st.info('This role has no work-order listing operation.')
        return
    st.write('Work orders')
    st.dataframe(orders, hide_index=True, alt='Work orders visible to your account')
    if not orders:
        return
    order = st.selectbox('Work order', orders, format_func=lambda o: f"{o['site']} · {o['status']} · {o['id']}")
    if role in ('admin', 'supervisor'):
        with st.form('assign'):
            worker = st.text_input('Worker profile UUID')
            if st.form_submit_button('Assign worker'):
                body = {'worker_id': resource_id(worker)}
                result = call('POST', f"/work-orders/{order['id']}/assign", intent('assign', [order['id'], body]), json=body)
                st.success('Assignment saved.')
                st.json(result)
        with st.form('assign_reviewer'):
            reviewer = st.text_input('Expert reviewer UUID')
            if st.form_submit_button('Assign expert reviewer'):
                body = {'reviewer_id': resource_id(reviewer)}
                st.json(call('POST', f"/work-orders/{order['id']}/reviewer",
                             intent('reviewer', [order['id'], body]), json=body))
    if role == 'worker' and st.button('Start or resume session'):
        result = call('POST', f"/work-orders/{order['id']}/start", intent('start', order['id']))
        st.session_state.active_session = result['id']
        st.session_state.pop('session_input', None)
        st.success('Session selected.')
        st.code(result['id'], language=None)


def selected_session():
    if 'session_input' not in st.session_state:
        st.session_state.session_input = st.session_state.active_session
    value = st.text_input('Session UUID', key='session_input')
    if not value:
        st.info('Start a session from Work assignment or enter its UUID.')
        return None
    sid = resource_id(value)
    st.session_state.active_session = sid
    return sid


def evidence():
    st.subheader('Evidence capture')
    sid = selected_session()
    if not sid:
        return
    st.caption('Uploads preserve original evidence. Candidates must be entered and confirmed separately.')
    modality = st.selectbox('File modality', ['image', 'audio', 'document'])
    camera = st.camera_input('Capture a photograph') if modality == 'image' else None
    with st.form('upload'):
        upload = st.file_uploader('Evidence file', max_upload_size=25,
                                  type={'image': ['png', 'jpg', 'jpeg', 'webp'],
                                        'audio': ['wav', 'ogg', 'flac', 'mp3'],
                                        'document': ['pdf']}[modality])
        if modality == 'image' and (camera or upload):
            try:
                st.image(camera or upload, caption='Image preview', alt='Photograph selected for evidence upload')
            except (ValueError, OSError):
                st.warning('Preview unavailable. Check the image format before uploading.')
        if st.form_submit_button('Upload evidence'):
            upload = camera or upload
            if upload is None:
                raise ConsoleError('Choose a file first.')
            data = upload.getvalue()
            key = intent('upload', [sid, modality, hashlib.sha256(data).hexdigest()])
            result = call('POST', f'/sessions/{sid}/evidence', key, data={'modality': modality},
                          files={'file': ('evidence.pdf' if modality == 'document' else 'evidence.bin',
                                          data, 'application/pdf' if modality == 'document' else 'application/octet-stream')})
            st.session_state.uploads[result['id']] = {'session': sid, 'modality': modality}
            st.success('Evidence received.')
            st.code(result['id'], language=None)
    with st.form('text_evidence', clear_on_submit=True):
        note = st.text_area('Text evidence')
        if st.form_submit_button('Save text evidence'):
            result = call('POST', f'/sessions/{sid}/text', intent('text', [sid, note]), json={'text': note})
            st.session_state.uploads[result['id']] = {'session': sid, 'modality': 'text'}
            st.success('Text evidence received.')
            st.code(result['id'], language=None)
    available = [{'id': eid, **v} for eid, v in st.session_state.uploads.items() if v['session'] == sid]
    st.dataframe(available, hide_index=True, alt='Evidence uploaded in this console session')
    with st.form('candidate'):
        st.write('Record a manual observation candidate')
        field_key = st.text_input('Template field key')
        raw = st.text_input('Value', help='Enter a number, text or JSON value.')
        unit = st.text_input('Unit, if applicable')
        evidence_id = st.text_input('Source evidence UUID')
        modality = st.selectbox('Source modality', ['text', 'image', 'audio', 'document'])
        locator = st.text_input('Source locator, if known')
        asset = st.text_input('Asset ID')
        measurement = st.text_input('Measurement type')
        period = st.text_input('Measurement period')
        if st.form_submit_button('Record candidate'):
            try:
                value = json.loads(raw)
            except json.JSONDecodeError:
                value = raw
            body = {'field_key': field_key, 'raw_value': value, 'unit': unit or None,
                    'context': {'asset_id': asset or None, 'measurement_type': measurement or None, 'period': period or None},
                    'sources': [{'evidence_id': resource_id(evidence_id), 'modality': modality, 'locator': locator or None}]}
            result = call('POST', f'/sessions/{sid}/observations', intent('candidate', [sid, body]), json=body)
            st.success('Candidate recorded.')
            st.code(result['id'], language=None)


def intelligence():
    st.subheader('Workflow and evidence intelligence')
    sid = selected_session()
    if not sid:
        return
    session = call('GET', f'/sessions/{sid}')
    a, b, c = st.columns(3)
    a.metric('Workflow state', session['status'])
    b.metric('Confirmed fields', f"{session['completed']} / {session['required']}")
    c.metric('Revision', session['revision'])
    action = call('GET', f'/sessions/{sid}/next-action')
    st.write('Next action')
    st.json(action)
    st.write('Unresolved issues and contradictions')
    conflicts = [issue for issue in session['issues'] if issue.get('code') == 'contradiction']
    if conflicts:
        st.warning(f'{len(conflicts)} contradictory observation pair(s) require review.')
    st.json(session['issues'])
    observations = call('GET', f'/sessions/{sid}/observations')
    st.write('Observation history')
    st.json(observations)
    if st.session_state.profile['role'] == 'worker' and observations:
        by_id = {o['id']: o for o in observations}
        with st.form('confirm'):
            oid = st.selectbox('Observation to confirm or correct', list(by_id),
                               format_func=lambda i: f"{by_id[i]['field_key']} · revision {by_id[i]['revision']} · {i}")
            decision = st.selectbox('Decision', ['confirm', 'correct'])
            corrected = st.text_input('Corrected value', help='Used only for correction. Enter a number, text or JSON value.')
            reason = st.text_input('Reason for correction')
            if st.form_submit_button('Submit decision'):
                revision = max(o['revision'] for o in observations if o['field_key'] == by_id[oid]['field_key'])
                try:
                    value = json.loads(corrected)
                except json.JSONDecodeError:
                    value = corrected
                body = {'observation_id': oid, 'expected_revision': revision, 'decision': decision,
                        'corrected_value': value if decision == 'correct' else None, 'reason': reason or None}
                result = call('POST', f'/sessions/{sid}/confirmations', intent('confirm', [sid, body]), json=body)
                st.success('Decision recorded.')
                st.json(result)
    graph = call('GET', f'/sessions/{sid}/evidence-graph')
    st.write('Evidence graph')
    nodes, edges = graph.get('nodes', []), graph.get('edges', [])
    if nodes:
        st.echarts_chart({'tooltip': {}, 'series': [{'type': 'graph', 'layout': 'force',
            'roam': True, 'label': {'show': True, 'fontSize': 9}, 'force': {'repulsion': 180},
            'data': [{'name': n['id'], 'value': n.get('kind', '')} for n in nodes],
            'links': [{'source': e['source'], 'target': e['target'], 'value': e.get('kind', '')} for e in edges]}]},
            height=420, alt='Evidence, observation, canonical field and rule dependencies')
    else:
        st.info('No graph nodes yet.')
    st.dataframe(edges, hide_index=True, alt='Graph relationships including conflicts and supersession')


def speech():
    st.subheader('Speech testing')
    sid = selected_session()
    if not sid:
        return
    st.caption('Record a short clip, stop recording, then explicitly submit it. Use mono WAV up to 30 seconds.')
    recording = st.audio_input('Push to talk — start and stop recording', sample_rate=16000)
    language = st.selectbox('Spoken language', ['unknown', 'hi-IN', 'en-IN', 'od-IN'])
    codemix = st.checkbox('Preserve code-mixed wording', value=True)
    consent = st.checkbox('I approve sending this recording for transcription')
    if st.button('Save and transcribe recording', disabled=not (recording and consent)):
        data = recording.getvalue()
        audio = call('POST', f'/sessions/{sid}/evidence', intent('speech-upload', [sid, hashlib.sha256(data).hexdigest()]),
                     data={'modality': 'audio'}, files={'file': ('recording.wav', data, 'audio/wav')})
        result = call('POST', f"/sessions/{sid}/speech/transcriptions/{audio['id']}",
                      intent('speech-transcribe', [sid, audio['id'], language, codemix]),
                      json={'language': language, 'codemix': codemix, 'consent': True})
        st.session_state.speech_result = (sid, result)
    with st.form('speech_text_fallback'):
        typed = st.text_area('Typed input fallback', max_chars=10000)
        save_text = st.form_submit_button('Save typed input')
    if save_text and typed.strip():
        evidence = call('POST', f'/sessions/{sid}/text', intent('speech-text', [sid, typed]), json={'text': typed})
        st.session_state.speech_result = (sid, {'id': evidence['id'], 'audio_evidence_id': None, 'text': typed})
    saved = st.session_state.get('speech_result')
    if saved and saved[0] == sid:
        transcript = saved[1]
        st.write('Transcript for review')
        st.text(transcript['text'])
        st.caption(f"Text evidence {transcript['id']}")
        if transcript.get('audio_evidence_id'):
            st.caption(f"Audio evidence {transcript['audio_evidence_id']}")
        fields = st.text_input('Template field keys, separated by commas')
        allow = st.checkbox('I approve sending the transcript to the configured language model')
        if st.button('Extract reviewable suggestions', disabled=not (allow and fields.strip())):
            audio_linked = bool(transcript.get('audio_evidence_id'))
            path = 'speech/extract' if audio_linked else 'text/extract'
            source_key = 'transcript_id' if audio_linked else 'evidence_id'
            result = call('POST', f'/sessions/{sid}/{path}', json={
                source_key: transcript['id'], 'field_keys': [f.strip() for f in fields.split(',') if f.strip()],
                'consent': True})
            st.session_state.speech_suggestions = (sid, transcript['id'], result['suggestions'],
                                                   result.get('clarifications', []))
        suggestions = st.session_state.get('speech_suggestions')
        if suggestions and suggestions[:2] == (sid, transcript['id']):
            for question in suggestions[3]:
                st.text(question)
            asset = st.text_input('Measurement asset ID, if required')
            measurement = st.text_input('Measurement type, if required')
            period = st.text_input('Measurement period, if required')
            for index, suggestion in enumerate(suggestions[2]):
                observation = {**suggestion['observation'], 'context': {
                    'asset_id': asset or None, 'measurement_type': measurement or None, 'period': period or None}}
                st.text(f"{observation['field_key']}: {observation['raw_value']} {observation.get('unit') or ''}")
                if suggestion['question']:
                    st.text(suggestion['question'])
                if st.button('Record unconfirmed candidate', key=f"speech-{transcript['id']}-{index}"):
                    recorded = call('POST', f'/sessions/{sid}/observations',
                                    intent('speech-candidate', [sid, observation]), json=observation)
                    st.session_state.speech_pending = (sid, recorded, suggestion.get('question'))
                    st.success('Candidate recorded for review.')
    pending = st.session_state.get('speech_pending')
    if pending and pending[0] == sid:
        _, observation, question = pending
        st.text(question or f"Confirm {observation['field_key']}.")
        with st.form('speech_confirmation'):
            decision = st.selectbox('Review decision', ['confirm', 'correct'])
            corrected = st.text_input('Corrected value, if needed')
            reason = st.text_input('Reason for correction')
            submit = st.form_submit_button('Submit speech confirmation')
        if submit:
            try:
                value = json.loads(corrected)
            except json.JSONDecodeError:
                value = corrected
            body = {'observation_id': observation['id'], 'expected_revision': observation['revision'],
                    'decision': decision, 'corrected_value': value if decision == 'correct' else None,
                    'reason': reason or None}
            call('POST', f'/sessions/{sid}/confirmations', intent('speech-confirm', [sid, body]), json=body)
            st.session_state.pop('speech_pending', None)
            st.success('Review decision saved.')
    st.write('Text and spoken response')
    with st.form('speech_response'):
        text = st.text_area('Response text', max_chars=2500)
        voice = st.selectbox('Response language', ['en-IN', 'hi-IN', 'od-IN'])
        approve = st.checkbox('I approve sending this text for speech synthesis')
        submitted = st.form_submit_button('Synthesize response')
    if submitted:
        if not approve or not text.strip():
            raise ConsoleError('Enter text and approve synthesis first.')
        audio = call('POST', f'/sessions/{sid}/speech/synthesize', binary=True,
                     json={'text': text, 'language_code': voice, 'consent': True})
        st.audio(audio, format='audio/wav', alt='Synthesized response')
    st.caption('Text evidence and manual candidates remain available in Evidence capture.')


def vision():
    st.subheader('Image and OCR testing')
    sid = selected_session()
    if not sid:
        return
    st.caption('Upload or capture a photograph in Evidence capture first. Results require human review.')
    images = [eid for eid, value in st.session_state.uploads.items()
              if value['session'] == sid and value['modality'] == 'image']
    image_id = st.text_input('Image evidence UUID', value=images[-1] if images else '')
    if not image_id:
        return
    image_id = resource_id(image_id)
    if st.button('Inspect image quality'):
        st.json(call('GET', f'/sessions/{sid}/images/{image_id}/quality'))
    with st.form('image_analysis'):
        keys = st.text_input('Template field keys, comma separated')
        asset = st.text_input('Image asset ID')
        measurement = st.text_input('Image measurement type')
        period = st.text_input('Image measurement period')
        external = st.checkbox('I approve sending this image to configured vision providers if local OCR is insufficient')
        models = st.text_input('Approved provider and model pairs, comma separated',
                               placeholder='gemini:gemini-3.5-flash-lite')
        budget = st.number_input('Maximum external requests', min_value=1, max_value=3, value=1, step=1)
        record = st.checkbox('Record unconfirmed candidates in the workflow')
        if st.form_submit_button('Analyze image'):
            pairs = [p.strip().split(':', 1) for p in models.split(',') if p.strip()] if external else []
            if any(len(p) != 2 for p in pairs):
                raise ConsoleError('Enter approved models as provider:model pairs.')
            body = {'field_keys': [k.strip() for k in keys.split(',') if k.strip()],
                    'context': {'asset_id': asset or None, 'measurement_type': measurement or None,
                                'period': period or None},
                    'allow_external': external, 'record_candidates': record, 'max_external_calls': int(budget),
                    'approved_models': [{'provider': p[0], 'model': p[1]} for p in pairs]}
            result = call('POST', f'/sessions/{sid}/images/{image_id}/analyze', json=body)
            st.session_state.image_result = (sid, result)
    saved = st.session_state.get('image_result')
    if saved and saved[0] == sid and saved[1]['source_id'] == image_id:
        result = saved[1]
        st.write('Quality', result['quality'])
        st.write('Local OCR status', result['ocr_status'])
        st.write('OCR lines')
        st.json(result['spans'])
        st.write('Extraction candidates and source links')
        st.json(result['candidates'])
        st.write('Provider', result.get('provider') or 'Local OCR')
        if result.get('vision_mode'):
            st.write('Vision mode', result['vision_mode'])
        for recommendation in result['recommendations']:
            st.info(recommendation)
        if st.button('Inspect current contradictions'):
            st.json(call('GET', f'/sessions/{sid}').get('issues', []))
        st.caption('Use Workflow and graph to inspect recorded candidates and confirm or correct them.')
    st.caption('Provider diagnostics are available in the separate administrator panel.')


def workflow():
    st.subheader('Stateful workflow')
    sid = selected_session()
    if not sid:
        return
    st.caption('Each submission runs one event. Review candidates before recording or confirming them.')
    kind = st.selectbox('Workflow event', ['resume', 'transcribe', 'speech', 'text', 'image',
                                          'document', 'record', 'confirm', 'escalate', 'interrupt'])
    with st.form('workflow_event'):
        body = {'kind': kind}
        if kind in ('transcribe', 'speech', 'text', 'image', 'document'):
            evidence_id = st.text_input('Evidence or transcript UUID')
        if kind in ('speech', 'text', 'image', 'document'):
            fields = st.text_input('Required field keys, comma separated')
            options = {'field_keys': [v.strip() for v in fields.split(',') if v.strip()]}
        if kind in ('image', 'document'):
            asset = st.text_input('Workflow asset ID')
            measurement = st.text_input('Workflow measurement type')
            period = st.text_input('Workflow period')
            record = st.checkbox('Record unconfirmed candidates')
            options.update(context={'asset_id': asset or None, 'measurement_type': measurement or None,
                                    'period': period or None}, record_candidates=record)
        if kind in ('transcribe', 'speech', 'text'):
            consent = st.checkbox('Approve this processing request')
        if kind == 'transcribe':
            language = st.selectbox('Workflow speech language', ['unknown', 'hi-IN', 'en-IN', 'od-IN'])
            body.update(audio_id=evidence_id, options={'language': language, 'codemix': True, 'consent': consent})
        elif kind == 'speech':
            body['options'] = {**options, 'transcript_id': evidence_id, 'consent': consent}
        elif kind == 'text':
            body['options'] = {**options, 'evidence_id': evidence_id, 'consent': consent}
        elif kind in ('image', 'document'):
            body[kind + '_id'] = evidence_id
            body['options'] = options
        elif kind == 'record':
            payload = st.text_area('Observation JSON', placeholder='Paste a source-linked observation')
        elif kind == 'confirm':
            payload = st.text_area('Confirmation JSON', placeholder='Paste observation ID, revision and decision')
        elif kind == 'escalate':
            revision = st.number_input('Current session revision', min_value=1, value=1, step=1)
            reason = st.selectbox('Escalation reason', ['outside_authority', 'unresolved_evidence'])
            body.update(expected_revision=int(revision), reason=reason)
        submitted = st.form_submit_button('Run workflow event')
    if submitted:
        if kind in ('record', 'confirm'):
            try:
                body['observation' if kind == 'record' else 'confirmation'] = json.loads(payload)
            except json.JSONDecodeError:
                raise ConsoleError('Enter valid JSON for the selected event.') from None
        result = call('POST', f'/sessions/{sid}/workflow', intent('workflow', [sid, body]), json=body)
        st.session_state.workflow_result = (sid, result)
    saved = st.session_state.get('workflow_result')
    if saved and saved[0] == sid:
        st.json(saved[1])


def dossiers():
    st.subheader('Evidence dossiers and expert review')
    role = st.session_state.profile['role']
    if role == 'expert':
        if st.button('Load assigned review queue'):
            st.session_state.review_queue = call('GET', '/reviews/queue')
        queue = st.session_state.get('review_queue', [])
        if queue:
            entry = st.selectbox('Assigned dossier', queue, format_func=lambda r: f"Revision {r['version']} · {r['id']}")
            if st.button('Open assigned session'):
                st.session_state.active_session = entry['session_id']
                st.session_state.session_input = entry['session_id']
                st.rerun()
    sid = selected_session()
    if not sid:
        return
    base = f'/sessions/{sid}'
    if st.button('Preview dossier'):
        st.session_state.dossier = call('GET', base + '/reports/preview')
    if st.button('Load dossier history'):
        st.session_state.report_history = call('GET', base + '/reports')
    history = st.session_state.get('report_history', [])
    history = [r for r in history if r['session_id'] == sid]
    if history:
        selected = st.selectbox('Dossier revision', history, format_func=lambda r: f"Revision {r['version']}")
        if st.button('Inspect selected dossier'):
            st.session_state.dossier = call('GET', '/reports/' + selected['id'])
        rid = selected['id']
        if st.button('Download PDF export'):
            data = call('GET', f'/reports/{rid}/pdf', binary='application/pdf')
            st.download_button('Save dossier PDF', data, file_name='dossier.pdf', mime='application/pdf')
        if st.button('Download HTML export'):
            data = call('GET', f'/reports/{rid}/html', binary='text/html')
            st.download_button('Save dossier HTML', data, file_name='dossier.html', mime='text/html')
        if st.button('Load audit references'):
            st.json(call('GET', f'/reports/{rid}/audit'))
        if role == 'expert' and selected.get('review') is None:
            state = call('GET', base)
            with st.form('expert_review'):
                outcome = st.selectbox('Review outcome', ['reviewed', 'rework_requested', 'escalated'])
                remark = st.text_area('Review remarks JSON', placeholder='[{"text":"...", "observation_ids":[]}]')
                confirm = st.checkbox('I explicitly submit this human review')
                submitted = st.form_submit_button('Submit expert review')
            if submitted:
                try:
                    remarks = json.loads(remark)
                except json.JSONDecodeError:
                    raise ConsoleError('Enter valid review remarks JSON.') from None
                if not confirm:
                    raise ConsoleError('Confirm the review action first.')
                body = {'expected_revision': selected['version'], 'expected_session_revision': state['revision'],
                        'outcome': outcome, 'remarks': remarks}
                result = call('POST', f'/reports/{rid}/review', intent('review', [rid, body]), json=body)
                st.json(result)
                st.session_state.pop('report_history', None)
                st.session_state.pop('review_queue', None)
    dossier = st.session_state.get('dossier')
    if dossier and dossier['session_id'] == sid:
        st.json(dossier)
        if dossier.get('evidence'):
            evidence_id = st.selectbox('Original evidence', dossier['evidence'], format_func=lambda e: e['id'])['id']
            if st.button('Retrieve authorized original'):
                data = call('GET', base + f'/evidence/{evidence_id}/original', binary='application/octet-stream')
                st.download_button('Save original evidence', data, file_name='evidence.bin')
        if role == 'worker' and dossier['status'] == 'preview':
            with st.form('submit_dossier'):
                unresolved = st.checkbox('Submit an explicitly escalated incomplete dossier')
                confirm = st.checkbox('I explicitly submit this dossier')
                submitted = st.form_submit_button('Submit dossier')
            if submitted:
                if not confirm:
                    raise ConsoleError('Confirm the submission first.')
                body = {'expected_revision': dossier['session']['revision'], 'allow_unresolved': unresolved}
                result = call('POST', base + '/submit', intent('submit', [sid, body]), json=body)
                st.session_state.dossier = result
                st.session_state.pop('report_history', None)
                st.json(result)


def documents():
    st.subheader('Document testing')
    sid = selected_session()
    if not sid:
        return
    ids = [eid for eid, value in st.session_state.uploads.items()
           if value['session'] == sid and value['modality'] == 'document']
    document_id = st.text_input('Document evidence UUID', value=ids[-1] if ids else '')
    if not document_id:
        return
    document_id = resource_id(document_id)
    base = f'/sessions/{sid}/documents/{document_id}'
    if st.button('Inspect document status'):
        st.json(call('GET', base + '/status'))
    if st.button('Retrieve original PDF'):
        data = call('GET', base + '/original', binary='application/pdf')
        st.download_button('Download authorized original', data, file_name='evidence.pdf', mime='application/pdf')
    if st.session_state.profile['role'] != 'worker':
        return
    with st.form('document_analysis'):
        keys = st.text_input('Required field keys, comma separated')
        asset = st.text_input('Asset ID')
        measurement = st.text_input('Measurement type')
        period = st.text_input('Period')
        external = st.checkbox('Approve sending document text to the specified models')
        models = st.text_input('Approved provider:model pairs, comma separated')
        budget = st.number_input('Document external request budget', min_value=1, max_value=3, value=1)
        record = st.checkbox('Record unconfirmed document candidates')
        if st.form_submit_button('Analyze document'):
            pairs = [p.strip().split(':', 1) for p in models.split(',') if p.strip()] if external else []
            if any(len(p) != 2 for p in pairs):
                raise ConsoleError('Enter approved models as provider:model pairs.')
            body = {'field_keys': [k.strip() for k in keys.split(',') if k.strip()],
                    'context': {'asset_id': asset or None, 'measurement_type': measurement or None,
                                'period': period or None}, 'allow_external': external,
                    'approved_models': [{'provider': p[0], 'model': p[1]} for p in pairs],
                    'max_external_calls': int(budget), 'record_candidates': record}
            st.session_state.document_result = (sid, document_id, call('POST', base + '/analyze', json=body))
    saved = st.session_state.get('document_result')
    if saved and saved[:2] == (sid, document_id):
        result = saved[2]
        st.write('Page text and OCR results')
        st.json(result['pages'])
        st.write('Source-linked candidates')
        st.json(result['candidates'])
        st.write('Missing fields', result['missing_fields'])
        st.write('Ambiguous fields', result['ambiguous_fields'])
        for message in result['recommendations']:
            st.info(message)
        if result.get('execution_mode'):
            st.write('Provider mode', result['execution_mode'])
        if st.button('Inspect document conflicts and next action'):
            state = call('GET', f'/sessions/{sid}')
            st.json(state.get('issues', []))
            st.json(call('GET', f'/sessions/{sid}/next-action'))


def diagnostics():
    st.subheader('Provider diagnostics')
    if st.session_state.profile['role'] == 'admin':
        if st.button('Inspect backend diagnostics'):
            report = call('GET', '/provider-diagnostics')
            st.caption('Process-local request history. Model identifiers are fingerprints.')
            st.write('Future AGI', report['future_agi'])
            st.dataframe(report['providers'], hide_index=True, alt='Configured provider health and policy')
            st.json(report['recent'])
    else:
        st.info('Backend diagnostics require an administrator account.')
    st.caption('Offline mock scenarios below. Viewing diagnostics never calls providers.')
    path = Path(__file__).parent / 'fixtures' / 'provider_diagnostics.json'
    if not path.exists():
        st.info('Generate the mock report using the command in the console README.')
        return
    try:
        report = json.loads(path.read_text(encoding='utf-8'))
        # Only the fixed fields produced by the offline harness are displayed.
        rows = [{k: row[k] for k in ('scenario', 'selected_provider', 'attempts', 'outcome')}
                for row in report['scenarios']]
        st.dataframe(rows, hide_index=True, alt='Mock routing outcomes and attempt counts')
    except (OSError, ValueError, KeyError, TypeError):
        st.error('The local mock report is invalid.')


try:
    connection_check()
    if st.session_state.auth is None:
        login()
    else:
        with st.sidebar:
            st.write('Signed in as ' + st.session_state.profile['role'])
            if st.button('Sign out'):
                for key in list(st.session_state):
                    del st.session_state[key]
                st.rerun()
            section = st.radio('Console section', ['Work assignment', 'Evidence capture', 'Workflow and graph', 'Speech testing', 'Image testing', 'Document testing', 'Stateful workflow', 'Dossiers and review', 'Provider diagnostics'])
        if section == 'Work assignment':
            work()
        elif section == 'Evidence capture':
            evidence()
        elif section == 'Workflow and graph':
            intelligence()
        elif section == 'Speech testing':
            speech()
        elif section == 'Image testing':
            vision()
        elif section == 'Document testing':
            documents()
        elif section == 'Stateful workflow':
            workflow()
        elif section == 'Dossiers and review':
            dossiers()
        else:
            diagnostics()
except ConsoleError as error:
    st.error(str(error))
