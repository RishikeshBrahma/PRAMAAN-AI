"""Authorized speech processing and reviewable, source-linked extraction suggestions."""
import asyncio
import base64
import hashlib
from typing import Literal
from uuid import UUID, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.ai.observability import observed
from app.ai.providers.router import ProviderRouter, RouteRequest
from app.ai.providers.text import TextExtraction, TextInput, TextSource
from app.ai.speech.sarvam import (InputLanguage, Language, SpeechAudio, SpeechInput, SynthesisInput,
                                  TranscriptResult, validate_wav)
from app.core.errors import AppError
from app.intelligence.normalization import normalize
from app.intelligence.schemas import FieldSpec, ObservationInput, Source
from app.repositories.base import EvidenceRecord, TaskRepository
from app.privacy import external_source, permitted_scopes, reject_sensitive, scoped_text, session_policy, source_fields, task_prompt
from app.schemas.tasks import Evidence, Profile, Session
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService
from app.storage.private import EvidenceStorage, evidence_object_key


class SpeechOptions(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: InputLanguage = 'unknown'
    codemix: bool = True
    consent: StrictBool = False


class Transcript(BaseModel):
    id: UUID
    audio_evidence_id: UUID
    language_code: Language | None
    text: str = Field(repr=False)


class ExtractSpeech(BaseModel):
    model_config = ConfigDict(extra='forbid')
    transcript_id: UUID
    field_keys: list[str] = Field(min_length=1, max_length=100)
    consent: StrictBool = False


class ExtractText(BaseModel):
    model_config = ConfigDict(extra='forbid')
    evidence_id: UUID
    field_keys: list[str] = Field(min_length=1, max_length=100)
    consent: StrictBool = False


class Suggestion(BaseModel):
    observation: ObservationInput
    needs_confirmation: bool
    question: str | None = None


class SpeechSuggestions(BaseModel):
    suggestions: list[Suggestion]
    trace_id: UUID | None
    clarifications: list[str] = Field(default_factory=list)


class Speak(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=2500, repr=False)
    language_code: Language
    consent: StrictBool = False


class SpeechService:
    def __init__(self, repository: TaskRepository, tasks: TaskService, intelligence: IntelligenceService,
                 storage: EvidenceStorage, router: ProviderRouter):
        self.repository, self.tasks, self.intelligence = repository, tasks, intelligence
        self.obs = intelligence.observability
        self.storage, self.router = storage, router

    def _evidence(self, session_id: UUID, evidence_id: UUID, modality: str) -> EvidenceRecord:
        record = self.repository.evidence(evidence_id)
        if not record or record.evidence.session_id != session_id or record.evidence.modality != modality:
            raise AppError(404, 'not_found', 'Evidence not found.')
        return record

    def _read(self, record: EvidenceRecord) -> bytes:
        data = self.storage.get(evidence_object_key(self.repository, record))
        if hashlib.sha256(data).hexdigest() != record.sha256:
            raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')
        return data

    def transcript(self, actor: Profile, session_id: UUID, transcript_id: UUID) -> Transcript:
        self.tasks.require_worker_session(actor, session_id)
        record = self._evidence(session_id, transcript_id, 'text')
        metadata = record.quality or {}
        try:
            audio_id = UUID(metadata['audio_evidence_id'])
        except (KeyError, ValueError, TypeError):
            raise AppError(404, 'not_found', 'Speech transcript not found.') from None
        self._evidence(session_id, audio_id, 'audio')
        return Transcript(id=transcript_id, audio_evidence_id=audio_id,
                          language_code=metadata.get('language_code'), text=self._read(record).decode('utf-8'))

    @observed('speech.process')
    def transcribe(self, actor: Profile, session_id: UUID, audio_id: UUID, options: SpeechOptions, key: str) -> Transcript:
        session = self.tasks.require_worker_session(actor, session_id)
        if not options.consent:
            raise AppError(403, 'consent_required', 'Explicit speech processing consent is required.')
        record = self._evidence(session_id, audio_id, 'audio')
        policy = session_policy(self.repository, session)
        external_source(record, policy, 'audio')
        data = self._read(record)
        validate_wav(data)

        def process() -> Evidence:
            self.tasks.require_worker_session(actor, session_id)
            session = self.repository.lock_session(session_id)
            if not session or session.status in {'submitted', 'reviewed', 'escalated'}:
                raise AppError(409, 'invalid_state', 'Session cannot accept evidence.')
            snapshot = self.repository.snapshot(session_id, session.revision)
            if snapshot is None:
                raise AppError(409, 'snapshot_unavailable', 'The current intelligence snapshot is unavailable.')
            request = RouteRequest(uuid4(), 'stt', SpeechInput(data, options.language, options.codemix),
                                   consent=True, approved_scopes=permitted_scopes(self.router, policy, 'stt'))
            result = asyncio.run(self.router.route(request, TranscriptResult))
            transcript = TranscriptResult.model_validate(result.value.model_dump())
            reject_sensitive(transcript.transcript)
            encoded = transcript.transcript.encode('utf-8')
            digest = hashlib.sha256(encoded).hexdigest()
            evidence_id = uuid5(session_id, f'speechTranscribe:{actor.id}:{key}')
            object_key = f'sessions/{session_id}/{evidence_id}/{digest}'
            self.storage.put(object_key, encoded, 'text/plain; charset=utf-8')
            evidence = Evidence(id=evidence_id, session_id=session_id, modality='text', status='received')
            self.repository.save_evidence(EvidenceRecord(evidence, object_key, digest, 'text/plain; charset=utf-8',
                len(encoded), actor.id, hashlib.sha256(('speechTranscribe:' + key).encode()).hexdigest(),
                {'status': 'unknown', 'signals': ['transcribed'], 'audio_evidence_id': str(audio_id),
                 'language_code': transcript.language_code,
                 'policy_fields': record.quality['policy_fields'],
                 'policy_version': record.quality['policy_version'], 'collection_purpose': 'transcription'}))
            updated = session.model_copy(update={'revision': session.revision + 1})
            self.repository.save_session(updated)
            self.repository.save_snapshot(session_id, updated.revision, snapshot)
            return evidence

        # The existing idempotency lock serializes identical requests, including across DB workers.
        evidence = self.tasks.once(actor, 'speechTranscribe', key, [str(session_id), str(audio_id),
                                  options.model_dump()], process)
        return self.transcript(actor, session_id, evidence.id)

    def extract(self, actor: Profile, session_id: UUID, body: ExtractSpeech) -> SpeechSuggestions:
        session = self.tasks.require_worker_session(actor, session_id)
        if not body.consent:
            raise AppError(403, 'consent_required', 'Explicit extraction consent is required.')
        transcript = self.transcript(actor, session_id, body.transcript_id)
        record = self._evidence(session_id, transcript.id, 'text')
        external_source(record, session_policy(self.repository, session), 'text')
        source_fields(record, body.field_keys)
        return self._extract(session, transcript.id, transcript.text, body.field_keys, transcript.audio_evidence_id)

    def extract_text(self, actor: Profile, session_id: UUID, body: ExtractText) -> SpeechSuggestions:
        session = self.tasks.require_worker_session(actor, session_id)
        if not body.consent:
            raise AppError(403, 'consent_required', 'Explicit extraction consent is required.')
        record = self._evidence(session_id, body.evidence_id, 'text')
        external_source(record, session_policy(self.repository, session), 'text')
        source_fields(record, body.field_keys)
        audio_id = (record.quality or {}).get('audio_evidence_id')
        if audio_id:
            return self.extract(actor, session_id, ExtractSpeech(transcript_id=body.evidence_id,
                                field_keys=body.field_keys, consent=True))
        try:
            text = self._read(record).decode('utf-8')
        except UnicodeDecodeError:
            raise AppError(422, 'invalid_text', 'Text evidence is invalid.') from None
        return self._extract(session, record.evidence.id, text, body.field_keys)

    @observed('observation.extract')
    def _extract(self, session: Session, text_id: UUID, text: str, field_keys: list[str],
                 audio_id: UUID | None = None) -> SpeechSuggestions:
        from app.services.documents import grounded_value

        _, fields, _ = self.intelligence._template(session)
        specs = {field.key: field for field in fields}
        policy = session_policy(self.repository, session)
        policy.fields(field_keys)
        if len(set(field_keys)) != len(field_keys) or not set(field_keys) <= specs.keys():
            raise AppError(422, 'unknown_field', 'Select unique fields from the task template.')
        if not 0 < len(text) <= 16000:
            raise AppError(422, 'invalid_text', 'Text exceeds the extraction limit.')
        text = scoped_text(text, tuple(field_keys))
        if not text:
            raise AppError(422, 'manual_review', 'No labelled task fields were found. Enter values manually.')
        content = TextInput(sources=(TextSource(id=text_id, text=text),), field_keys=tuple(field_keys))
        request = RouteRequest(uuid4(), 'text', content, (text_id,), consent=True,
                               approved_scopes=permitted_scopes(self.router, policy, 'text'))
        result = asyncio.run(self.router.route(request, TextExtraction))
        extracted = TextExtraction.model_validate(result.value.model_dump())
        suggestions = []
        clarifications = []
        for candidate in extracted.candidates:
            reject_sensitive(candidate.value, candidate.unit)
            if (candidate.field_key not in field_keys or candidate.source_id != str(text_id)
                    or candidate.locator is not None or not grounded_value(candidate.value, candidate.unit,
                        scoped_text(text, (candidate.field_key,)))):
                raise AppError(503, 'invalid_output', 'Extraction source could not be verified.')
            field: FieldSpec = specs[candidate.field_key]
            if normalize(candidate.value, candidate.unit, field).error:
                clarifications.append(f'Please repeat {field.key}' + (' and its unit.' if field.unit else '.'))
                continue
            sources: tuple[Source, ...] = (Source(evidence_id=text_id, modality='text'),)
            if audio_id:
                sources += (Source(evidence_id=audio_id, modality='audio'),)
            observation = ObservationInput(field_key=field.key, raw_value=candidate.value, unit=candidate.unit,
                                           sources=sources)
            question = (f'Confirm {field.key}: {candidate.value} {candidate.unit or ""}.'.strip()
                        if field.kind == 'number' or candidate.uncertain else None)
            suggestions.append(Suggestion(observation=observation, needs_confirmation=bool(question), question=question))
        return SpeechSuggestions(suggestions=suggestions, trace_id=result.trace_id, clarifications=clarifications)

    @observed('speech.synthesize')
    def speak(self, actor: Profile, session_id: UUID, body: Speak) -> bytes:
        self.tasks.require_worker_session(actor, session_id)
        if not body.consent:
            raise AppError(403, 'consent_required', 'Explicit speech processing consent is required.')
        reject_sensitive(body.text)
        policy = session_policy(self.repository, self.tasks.get_session(actor, session_id))
        if not task_prompt(body.text, policy):
            raise AppError(422, 'privacy_policy', 'Use a short task field prompt or display text instead.')
        request = RouteRequest(uuid4(), 'tts', SynthesisInput(text=body.text, language_code=body.language_code),
                               consent=True, approved_scopes=permitted_scopes(self.router, policy, 'tts'))
        result = asyncio.run(self.router.route(request, SpeechAudio))
        try:
            return base64.b64decode(SpeechAudio.model_validate(result.value.model_dump()).audio_b64, validate=True)
        except ValueError:
            raise AppError(503, 'invalid_output', 'Speech audio is unavailable.') from None
