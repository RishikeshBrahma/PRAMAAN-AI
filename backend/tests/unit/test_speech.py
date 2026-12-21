import asyncio
import base64
import io
import json
import math
import struct
import wave
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope, Status
from app.ai.providers.router import AdapterResult, ProviderRouter, ProviderUnavailable, Registration, RouteRequest
from app.ai.providers.text import TextExtraction
from app.ai.speech.sarvam import (SarvamAdapter, SpeechAudio, SpeechInput, SynthesisInput, TranscriptResult,
                                  speech_registrations, validate_wav)
from app.core.config import Settings
from app.core.errors import AppError
from app.main import create_app
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import rectangle


def wav_bytes(seconds=0.2, amplitude=5000):
    out = io.BytesIO()
    with wave.open(out, 'wb') as wav:
        wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b''.join(struct.pack('<h', int(amplitude * math.sin(i * 0.1)))
                                 for i in range(int(16000 * seconds))))
    return out.getvalue()


def test_audio_validation():
    assert 0 < validate_wav(wav_bytes()).rms < 1
    for data in (b'not wav', wav_bytes()[:-10], wav_bytes(0.1, 0), wav_bytes(0.1, 32767)[:-3]):
        with pytest.raises(AppError):
            validate_wav(data)
    with pytest.raises(AppError) as error:
        validate_wav(wav_bytes(0.1, 0))
    assert error.value.code == 'poor_audio'


@pytest.mark.parametrize('language', ['hi-IN', 'en-IN', 'od-IN', 'unknown'])
def test_stt_rest_shape_and_no_retries(language):
    calls = []
    def handle(request):
        calls.append(request)
        assert request.url.path == '/speech-to-text'
        assert request.headers['api-subscription-key'] == 'synthetic-key'
        assert b'saaras:v4' in request.content and b'codemix' in request.content
        assert language.encode() in request.content
        return httpx.Response(200, json={'transcript': 'लंबाई 12 m', 'language_code': 'hi-IN'})
    adapter = SarvamAdapter(SecretStr('synthetic-key'), 'stt', enabled=True, transport=httpx.MockTransport(handle))
    result = asyncio.run(adapter.execute(RouteRequest(uuid4(), 'stt', SpeechInput(wav_bytes(), language), consent=True),
                                         TranscriptResult))
    assert TranscriptResult.model_validate(result.payload).transcript == 'लंबाई 12 m'
    assert len(calls) == 1


def test_tts_rest_shape_and_disabled_adapter():
    audio = wav_bytes()
    calls = []
    def handle(request):
        calls.append(request)
        body = json.loads(request.content)
        assert request.url.path == '/text-to-speech'
        assert body['model'] == 'bulbul:v3' and body['language_code'] == 'od-IN'
        return httpx.Response(200, json={'audios': [base64.b64encode(audio).decode()]})
    request = RouteRequest(uuid4(), 'tts', SynthesisInput(text='Synthetic', language_code='od-IN'), consent=True)
    adapter = SarvamAdapter(SecretStr('synthetic-key'), 'tts', enabled=True, transport=httpx.MockTransport(handle))
    result = asyncio.run(adapter.execute(request, SpeechAudio))
    assert base64.b64decode(SpeechAudio.model_validate(result.payload).audio_b64) == audio
    adapter.enabled = False
    with pytest.raises(Exception):
        asyncio.run(adapter.execute(request, SpeechAudio))
    assert len(calls) == 1


class FakeSpeech:
    is_mock = True

    def __init__(self, capability):
        self.capability, self.calls = capability, 0

    async def execute(self, request, schema):
        self.calls += 1
        if self.capability == 'stt':
            return AdapterResult({'transcript': 'Synthetic length is 12 m.', 'language_code': 'en-IN'})
        return AdapterResult({'audio_b64': base64.b64encode(wav_bytes()).decode()})


class FakeExtraction:
    is_mock = True

    async def execute(self, request, schema):
        source = request.source_ids[0]
        return AdapterResult({'candidates': [{'field_key': 'length', 'value': 12, 'unit': 'm',
            'source_id': str(source), 'locator': None, 'uncertain': True}]}, (source,))


def test_speech_workflow_and_authorization(settings, headers):
    stt, tts = FakeSpeech('stt'), FakeSpeech('tts')
    registrations = (Registration(Scope('sarvam', 'saaras:v4', 'stt'), stt, billing='free'),
                     Registration(Scope('sarvam', 'bulbul:v3', 'tts'), tts, billing='free'),
                     Registration(Scope('groq', 'synthetic-model', 'text'), FakeExtraction(), billing='free'))
    with TestClient(create_app(settings, provider_registrations=registrations)) as client:
        template = rectangle()
        order = client.post('/api/v1/work-orders', headers=headers('supervisor', 'create'),
            json={'template_id': str(template.id), 'site': 'Synthetic', 'priority': 'low'}).json()
        client.post(f"/api/v1/work-orders/{order['id']}/assign", headers=headers('supervisor', 'assign'),
                    json={'worker_id': str(MOCK_USERS['worker'])})
        session = client.post(f"/api/v1/work-orders/{order['id']}/start", headers=headers('worker', 'start')).json()
        path = f"/api/v1/sessions/{session['id']}"
        audio = client.post(path + '/evidence', headers=headers('worker', 'upload'),
            data={'modality': 'audio', 'field_keys': 'length'}, files={'file': ('recording.wav', wav_bytes(), 'audio/wav')}).json()
        endpoint = path + '/speech/transcriptions/' + audio['id']
        assert client.post(endpoint, headers=headers('other-worker', 'x'), json={'consent': True}).status_code == 404
        assert client.post(endpoint, headers=headers('worker', 't'), json={}).status_code == 403
        body = {'language': 'en-IN', 'codemix': True, 'consent': True}
        response = client.post(endpoint, headers=headers('worker', 't'), json=body)
        assert response.status_code == 200
        transcript = response.json()
        assert transcript['audio_evidence_id'] == audio['id']
        assert client.post(endpoint, headers=headers('worker', 't'), json=body).json() == transcript
        assert stt.calls == 1
        assert client.get(path + '/speech/transcripts/' + transcript['id'],
                          headers=headers('other-worker')).status_code == 404
        extraction = {'transcript_id': transcript['id'], 'field_keys': ['length'], 'consent': True}
        assert client.post(path + '/speech/extract', headers=headers('worker'),
                           json={**extraction, 'field_keys': ['invented']}).status_code == 422
        result = client.post(path + '/speech/extract', headers=headers('worker'), json=extraction)
        assert result.status_code == 200
        suggestion = result.json()['suggestions'][0]
        assert suggestion['needs_confirmation'] and '12' in suggestion['question']
        observation = suggestion['observation']
        assert {s['evidence_id'] for s in observation['sources']} == {audio['id'], transcript['id']}
        recorded = client.post(path + '/observations', headers=headers('worker', 'candidate'), json=observation)
        assert recorded.status_code == 201 and recorded.json()['status'] == 'unconfirmed'
        text = client.post(path + '/text', headers=headers('worker', 'typed'), json={'text': 'Synthetic length is 12 m.', 'field_keys': ['length']}).json()
        typed_request = {'evidence_id': text['id'], 'field_keys': ['length'], 'consent': True}
        assert client.post(path + '/text/extract', headers=headers('other-worker'), json=typed_request).status_code == 404
        assert client.post(path + '/text/extract', headers=headers('worker'), json={**typed_request, 'consent': False}).status_code == 403
        typed = client.post(path + '/text/extract', headers=headers('worker'), json=typed_request).json()
        assert [s['evidence_id'] for s in typed['suggestions'][0]['observation']['sources']] == [text['id']]
        spoken = client.post(path + '/speech/synthesize', headers=headers('worker'),
                             json={'text': 'Confirm length', 'language_code': 'en-IN', 'consent': True})
        assert spoken.status_code == 200 and spoken.content[:4] == b'RIFF' and tts.calls == 1
        assert client.post(path + '/speech/synthesize', headers=headers('worker'),
                           json={'text': 'Confirm', 'language_code': 'en-IN'}).status_code == 403


def test_live_speech_is_not_registered_by_default(settings):
    assert speech_registrations(settings) == ()


def test_speech_rate_limit_skips_and_billing_gates():
    calls = []
    def handle(request):
        calls.append(request)
        return httpx.Response(429, headers={'Retry-After': '60'})
    settings = Settings(_env_file=None, app_env='test', auth_mode='mock', persistence_mode='memory',
        ai_mode='live', enable_live_speech=True, provider_free_tier_allowlist='sarvam')
    adapter = SarvamAdapter(SecretStr('synthetic-key'), 'stt', enabled=True, transport=httpx.MockTransport(handle))
    scope = Scope('sarvam', 'saaras:v4', 'stt')
    request = RouteRequest(uuid4(), 'stt', SpeechInput(wav_bytes()), consent=True)
    for billing in ('paid', 'unknown'):
        router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), (Registration(scope, adapter, billing=billing),))
        with pytest.raises(ProviderUnavailable):
            asyncio.run(router.route(request, TranscriptResult))
    assert not calls
    registry = HealthRegistry(MemoryHealthStore())
    router = ProviderRouter(settings, registry, (Registration(scope, adapter, billing='free'),))
    for _ in range(2):
        with pytest.raises(ProviderUnavailable):
            asyncio.run(router.route(request, TranscriptResult))
    assert len(calls) == 1 and registry.peek(scope).status == Status.RATE_LIMITED
