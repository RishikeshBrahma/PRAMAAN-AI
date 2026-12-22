import hashlib
from dataclasses import asdict
from typing import Literal
from uuid import UUID, uuid5

from app.ai.observability import Observability, observed
from app.ai.documents.pdf import inspect_pdf
from app.core.errors import AppError
from app.intelligence.quality import assess
from app.intelligence.schemas import Modality
from app.privacy import collection_fields, reject_sensitive, session_policy
from app.repositories.base import EvidenceRecord, TaskRepository
from app.schemas.tasks import Evidence, Profile
from app.services.tasks import TaskService
from app.storage.private import EvidenceStorage, evidence_object_key


def detect_mime(data: bytes, modality: str) -> str:
    if modality == 'document' and data.startswith(b'%PDF-'):
        return 'application/pdf'
    if modality == 'image':
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'image/png'
        if data.startswith(b'\xff\xd8\xff'):
            return 'image/jpeg'
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            return 'image/webp'
    if modality == 'audio':
        if data[:4] == b'RIFF' and data[8:12] == b'WAVE':
            return 'audio/wav'
        if data.startswith(b'OggS'):
            return 'audio/ogg'
        if data.startswith(b'fLaC'):
            return 'audio/flac'
        if data.startswith(b'ID3') or (len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0):
            return 'audio/mpeg'
    raise AppError(415, 'unsupported_media', 'File content does not match a supported evidence modality.')


class EvidenceService:
    def __init__(self, repository: TaskRepository, tasks: TaskService, storage: EvidenceStorage, max_bytes: int,
                 observability: Observability | None = None, max_pdf_pages: int = 50, intelligence=None):
        self.repository, self.tasks, self.storage, self.max_bytes = repository, tasks, storage, max_bytes
        self.observability = observability or Observability()
        self.max_pdf_pages = max_pdf_pages
        self.intelligence = intelligence

    @observed('evidence.ingest')
    def ingest(self, actor: Profile, session_id: UUID, key: str, modality: Modality, data: bytes,
               text: bool = False, declared_mime: str | None = None, field_keys: list[str] | None = None,
               purpose: Literal['task_evidence', 'human_correction'] = 'task_evidence') -> Evidence:
        self.tasks.require_worker_session(actor, session_id)
        with self.observability.operation('privacy.screen'):
            if text != (modality == 'text'):
                raise AppError(422, 'privacy_policy', 'Evidence modality is invalid.')
            if not data or len(data) > self.max_bytes:
                raise AppError(413, 'invalid_size', 'Evidence is empty or exceeds the upload limit.')
            if text:
                try:
                    reject_sensitive(data.decode('utf-8'))
                except UnicodeDecodeError:
                    raise AppError(422, 'invalid_text', 'Text evidence is invalid.') from None
        mime = 'text/plain; charset=utf-8' if text else detect_mime(data, modality)
        if modality == 'document' and declared_mime not in {None, '', 'application/pdf', 'application/octet-stream'}:
            raise AppError(415, 'unsupported_media', 'Document content type must be PDF.')
        digest = hashlib.sha256(data).hexdigest()
        operation = 'textEvidence' if text else 'uploadEvidence'

        def store() -> Evidence:
            self.tasks.require_worker_session(actor, session_id)
            session = self.repository.lock_session(session_id)
            if not session or session.status in {'submitted', 'reviewed', 'escalated'}:
                raise AppError(409, 'invalid_state', 'Session cannot accept evidence.')
            snapshot = self.repository.snapshot(session_id, session.revision)
            if snapshot is None:
                raise AppError(409, 'snapshot_unavailable', 'The current intelligence snapshot is unavailable.')
            with self.observability.operation('privacy.validate'):
                policy = session_policy(self.repository, session)
                recorded = {o.field_key for o in self.repository.observations(session_id)}
                selected = collection_fields(policy, field_keys, modality, set(snapshot.canonical), recorded, purpose)
            # Duplicate aliases share the original object and cannot be processed again.
            repeated = None
            if modality in {'text', 'audio'}:
                for previous in self.repository.session_evidence(session_id):
                    if (previous.sha256 == digest and previous.evidence.modality == modality
                            and not (previous.quality or {}).get('audio_evidence_id')
                            and not (previous.quality or {}).get('duplicate_of')):
                        if (previous.quality or {}).get('policy_fields', selected) != selected:
                            raise AppError(409, 'duplicate_evidence', 'This evidence is already registered for other fields.')
                        repeated = previous
                        break
            document_quality = inspect_pdf(data, self.max_pdf_pages) if modality == 'document' else None
            evidence_id = uuid5(session_id, operation + ':' + key)
            object_key = f'sessions/{session_id}/{evidence_id}/{digest}'
            evidence = Evidence(id=evidence_id, session_id=session_id, modality=modality, status='received')
            request_key = hashlib.sha256((operation + ':' + key).encode()).hexdigest()
            duplicate = repeated
            if modality == 'image':
                with self.observability.span('image.quality', {}) as annotate:
                    quality = asdict(assess(data, modality, max_bytes=self.max_bytes))
                    annotate({'outcome': 'success' if quality['status'] == 'acceptable' else 'invalid_input'})
            elif document_quality is not None:
                quality = document_quality
                duplicate = self.repository.document_by_hash(session_id, digest)
                if duplicate:
                    quality['duplicate_of'] = str(duplicate.evidence.id)
            else:
                quality = asdict(assess(data, modality, max_bytes=self.max_bytes))
            if modality == 'image':
                duplicate = self.repository.image_by_hash(session_id, digest)
                if duplicate:
                    quality['duplicate_of'] = str(duplicate.evidence.id)
            if modality == 'image' and quality.get('status') == 'poor':
                history = self.repository.observations(session_id)
                quality['field_revision'] = {
                    field: max((o.revision for o in history if o.field_key == field), default=0)
                    for field in selected}
            quality['policy_fields'] = selected
            quality['policy_version'] = policy.version
            quality['collection_purpose'] = purpose
            if duplicate:
                if (duplicate.quality or {}).get('policy_fields', selected) != selected:
                    raise AppError(409, 'duplicate_evidence', 'This evidence is already registered for other fields.')
                quality['duplicate_of'] = str(duplicate.evidence.id)
            else:
                self.storage.put(object_key, data, mime)
            self.repository.save_evidence(EvidenceRecord(evidence, object_key, digest, mime, len(data), actor.id, request_key, quality))
            if (self.intelligence is not None and modality == 'image'
                    and quality.get('status') == 'poor' and not duplicate):
                self.intelligence._recompute(session, self.repository.observations(session_id))
                return evidence
            updated = session.model_copy(update={'revision': session.revision + 1})
            self.repository.save_session(updated)
            self.repository.save_snapshot(session_id, updated.revision, snapshot)
            return evidence

        fingerprint = [str(session_id), modality, digest]
        if field_keys is not None or purpose != 'task_evidence':
            fingerprint.append(field_keys)
        if purpose != 'task_evidence':
            fingerprint.append(purpose)
        return self.tasks.once(actor, operation, key, fingerprint, store)

    def get(self, actor: Profile, session_id: UUID, evidence_id: UUID) -> Evidence:
        self.tasks.get_session(actor, session_id)
        record = self.repository.evidence(evidence_id)
        if record is None or record.evidence.session_id != session_id:
            raise AppError(404, 'not_found', 'Evidence not found.')
        return record.evidence

    def original(self, actor: Profile, session_id: UUID, evidence_id: UUID) -> tuple[bytes, str]:
        self.get(actor, session_id, evidence_id)
        record = self.repository.evidence(evidence_id)
        data = self.storage.get(evidence_object_key(self.repository, record))
        if hashlib.sha256(data).hexdigest() != record.sha256:
            raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')
        with self.repository.transaction():
            self.repository.append_audit(actor.id, 'readEvidence', {'resource_id': str(evidence_id),
                                                                     'session_id': str(session_id)})
        return data, record.mime
