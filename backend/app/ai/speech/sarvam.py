"""Bounded Sarvam REST adapters. No SDK, streaming, retries or implicit live calls."""
import base64
import io
import math
import struct
import wave
from dataclasses import dataclass, field
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.ai.providers.failures import AdapterFailure
from app.ai.providers.health import Scope
from app.ai.providers.router import AdapterResult, Registration, RouteRequest
from app.ai.providers.text import error_code
from app.core.config import Settings
from app.core.errors import AppError

Language = Literal['hi-IN', 'en-IN', 'od-IN']
InputLanguage = Literal['hi-IN', 'en-IN', 'od-IN', 'unknown']
MAX_AUDIO_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class AudioQuality:
    duration_seconds: float
    rms: float
    clipping_fraction: float


def validate_wav(data: bytes) -> AudioQuality:
    """Validate bounded mono PCM WAV and measure simple signal heuristics."""
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise AppError(413, 'invalid_audio', 'Audio must be at most 16 MiB.')
    try:
        with wave.open(io.BytesIO(data), 'rb') as wav:
            rate, frames = wav.getframerate(), wav.getnframes()
            if (wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != 'NONE'
                    or not 8000 <= rate <= 48000 or not 0 < frames <= rate * 30):
                raise ValueError
            raw = wav.readframes(frames)
            if len(raw) != frames * 2:
                raise ValueError
        samples = struct.iter_unpack('<h', raw)
        energy = 0
        clipped = 0
        for (sample,) in samples:
            energy += sample * sample
            clipped += abs(sample) >= 32760
        rms = math.sqrt(energy / frames) / 32768
        clipping = clipped / frames
        if rms < 0.001 or clipping > 0.1:
            raise AppError(422, 'poor_audio', 'Audio is too quiet or clipped. Please record again.')
        return AudioQuality(frames / rate, rms, clipping)
    except (wave.Error, EOFError, ValueError, struct.error):
        raise AppError(415, 'invalid_audio', 'Use a valid mono 16-bit PCM WAV up to 30 seconds.') from None


@dataclass(frozen=True)
class SpeechInput:
    audio: bytes = field(repr=False)
    language: InputLanguage = 'unknown'
    codemix: bool = True


class TranscriptResult(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)
    transcript: str = Field(min_length=1, max_length=16000, repr=False)
    language_code: Language | None = None


class SynthesisInput(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)
    text: str = Field(min_length=1, max_length=2500, repr=False)
    language_code: Language


class SpeechAudio(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)
    audio_b64: str = Field(min_length=1, max_length=24_000_000, repr=False)


class SarvamAdapter:
    is_mock = False

    def __init__(self, key: SecretStr, capability: Literal['stt', 'tts'], *,
                 enabled: bool = False, transport: httpx.AsyncBaseTransport | None = None, timeout: float = 8):
        self._key, self.capability = key, capability
        self.enabled, self.transport, self.timeout = enabled, transport, timeout

    async def execute(self, request: RouteRequest, schema: type[BaseModel]) -> AdapterResult:
        if not self.enabled or not request.consent or request.capability != self.capability:
            raise AdapterFailure(kind='invalid_input')
        content = request.content
        headers = {'api-subscription-key': self._key.get_secret_value()}
        kwargs: dict
        if self.capability == 'stt' and isinstance(content, SpeechInput) and schema is TranscriptResult:
            validate_wav(content.audio)
            kwargs = {'data': {'model': 'saaras:v4', 'mode': 'codemix' if content.codemix else 'transcribe',
                               'language_code': content.language},
                      'files': {'file': ('recording.wav', content.audio, 'audio/wav')}}
            path = '/speech-to-text'
        elif self.capability == 'tts' and isinstance(content, SynthesisInput) and schema is SpeechAudio:
            kwargs = {'json': {'text': content.text, 'language_code': content.language_code,
                               'model': 'bulbul:v3', 'speaker': 'shubh', 'output_audio_codec': 'wav'}}
            path = '/text-to-speech'
        else:
            raise AdapterFailure(kind='invalid_input')
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport,
                                         follow_redirects=False, trust_env=False) as client:
                response = await client.post('https://api.sarvam.ai' + path, headers=headers, **kwargs)
        except httpx.TimeoutException:
            raise AdapterFailure(kind='timeout') from None
        except httpx.HTTPError:
            raise AdapterFailure(kind='connection') from None
        if not 200 <= response.status_code < 300:
            code = None
            try:
                error = response.json().get('error', {})
                if isinstance(error, dict):
                    code = error_code(error)
            except (ValueError, AttributeError):
                pass
            raise AdapterFailure.from_http(response.status_code, code, response.headers)
        try:
            if len(response.content) > 24_000_000:
                raise ValueError
            body = response.json()
            if self.capability == 'stt':
                language = body.get('language_code')
                value = TranscriptResult(transcript=body['transcript'],
                    language_code=language if language in {'hi-IN', 'en-IN', 'od-IN'} else None)
            else:
                audio = base64.b64decode(body['audios'][0], validate=True)
                if audio[:4] != b'RIFF' or audio[8:12] != b'WAVE':
                    raise ValueError
                value = SpeechAudio(audio_b64=base64.b64encode(audio).decode('ascii'))
            return AdapterResult(value.model_dump())
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise AdapterFailure(kind='invalid_output') from None


def speech_registrations(settings: Settings) -> tuple[Registration, ...]:
    key = settings.sarvam_api_key
    if settings.ai_mode != 'live' or not settings.enable_live_speech or not key or not key.get_secret_value():
        return ()
    return tuple(Registration(Scope('sarvam', model, capability),
        SarvamAdapter(key, capability, enabled=True, timeout=settings.provider_attempt_timeout_seconds),
        billing=settings.sarvam_speech_billing)
        for capability, model in (('stt', 'saaras:v4'), ('tts', 'bulbul:v3')))
