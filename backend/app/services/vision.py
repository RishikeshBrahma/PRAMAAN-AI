"""Local-first image analysis. All observations remain unconfirmed until reviewed."""
import asyncio
import hashlib
import re
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.ai.observability import observed
from app.ai.providers.health import Scope
from app.ai.providers.router import ProviderRouter, ProviderUnavailable, RouteRequest
from app.ai.vision.ocr import OCR, OCRSpan, OCRUnavailable
from app.ai.vision.providers import PROMPT_VERSION, VisionExtraction, VisionInput
from app.core.config import Settings
from app.core.errors import AppError
from app.intelligence.normalization import normalize
from app.intelligence.quality import image_dimensions
from app.intelligence.schemas import (Context, ExtractionProvenance, FieldSpec, ObservationInput,
                                      Source, SUPPORTED_UNITS)
from app.repositories.base import EvidenceRecord, TaskRepository
from app.privacy import external_source, permitted_scopes, redact, reject_sensitive, sanitize_image, session_policy, source_fields
from app.schemas.tasks import Profile
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService
from app.storage.private import EvidenceStorage, evidence_object_key


class ApprovedVisionModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    provider: Literal['gemini', 'openai', 'groq']
    model: str = Field(min_length=1, max_length=80)


class ImageOptions(BaseModel):
    model_config = ConfigDict(extra='forbid')
    field_keys: list[str] = Field(min_length=1, max_length=100)
    context: Context = Field(default_factory=Context)
    allow_external: StrictBool = False
    approved_models: list[ApprovedVisionModel] = Field(default_factory=list, max_length=3)
    max_external_calls: int = Field(default=1, ge=1, le=3)
    record_candidates: StrictBool = False


class ImageCandidate(BaseModel):
    observation: ObservationInput
    normalized_value: str | float | int | None
    normalized_unit: str | None
    provenance: ExtractionProvenance
    uncertain: bool
    observation_id: UUID | None = None


class ImageUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class ImageAnalysis(BaseModel):
    id: UUID
    source_id: UUID
    quality: dict
    ocr_status: Literal['completed', 'unavailable', 'disabled']
    spans: list[OCRSpan] = Field(default_factory=list, repr=False)
    candidates: list[ImageCandidate] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    trace_id: UUID | None = None
    provider: str | None = None
    vision_mode: Literal['mock', 'live'] | None = None
    latency_ms: float | None = None
    attempts: int | None = None
    usage: ImageUsage | None = None


class _Uncached(Exception):
    def __init__(self, result: ImageAnalysis):
        self.result = result


def local_candidates(spans: list[OCRSpan], fields: list[FieldSpec]):
    # Only explicitly labelled values are extracted. Units must be visible.
    units = '|'.join(re.escape(u) for u in sorted(SUPPORTED_UNITS, key=len, reverse=True))
    for field in fields:
        label = re.escape(field.key).replace('_', r'[ _]')
        pattern = re.compile(r'^\s*' + label + r'\s*[:=]\s*(.+?)\s*$', re.IGNORECASE)
        for span in spans:
            match = pattern.match(span.text)
            if not match:
                continue
            value = match.group(1)
            unit = None
            if field.kind == 'number':
                number = re.fullmatch(r'([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(' + units + r')?', value)
                if not number:
                    continue
                value = float(number.group(1))
                unit = number.group(2)
            if normalize(value, unit, field).error:
                continue
            yield field, value, unit, span
            break


class ImageService:
    def __init__(self, repository: TaskRepository, tasks: TaskService, intelligence: IntelligenceService,
                 storage: EvidenceStorage, router: ProviderRouter, ocr: OCR, settings: Settings):
        self.repository, self.tasks, self.intelligence = repository, tasks, intelligence
        self.storage, self.router, self.ocr, self.settings = storage, router, ocr, settings
        self.obs = intelligence.observability

    def _record(self, session_id: UUID, image_id: UUID) -> EvidenceRecord:
        record = self.repository.evidence(image_id)
        if not record or record.evidence.session_id != session_id or record.evidence.modality != 'image':
            raise AppError(404, 'not_found', 'Image evidence not found.')
        return record

    def quality(self, actor: Profile, session_id: UUID, image_id: UUID) -> dict:
        self.tasks.require_worker_session(actor, session_id)
        return self._record(session_id, image_id).quality or {'status': 'unknown'}

    @observed('image.process')
    def analyze(self, actor: Profile, session_id: UUID, image_id: UUID, options: ImageOptions) -> ImageAnalysis:
        session = self.tasks.require_worker_session(actor, session_id)
        reject_sensitive(*options.context.model_dump().values())
        record = self._record(session_id, image_id)
        # Duplicate references are scoped to this session and checked again before reuse.
        duplicate = (record.quality or {}).get('duplicate_of')
        if duplicate:
            original = self._record(session_id, UUID(duplicate))
            if original.sha256 != record.sha256:
                raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')
            record = original
        _, fields, _ = self.intelligence._template(session)
        specs = {f.key: f for f in fields}
        policy = session_policy(self.repository, session)
        policy.require_method('local')
        policy.fields(options.field_keys, 'image')
        source_fields(record, options.field_keys)
        if len(set(options.field_keys)) != len(options.field_keys) or not set(options.field_keys) <= specs.keys():
            raise AppError(422, 'unknown_field', 'Select unique fields from the task template.')
        try:
            approved = tuple(Scope(m.provider, m.model, 'vision') for m in options.approved_models)
        except ValueError:
            raise AppError(422, 'invalid_approval', 'Approved vision models are invalid.') from None
        if options.allow_external and (not approved or len(set(approved)) != len(approved)):
            raise AppError(422, 'approval_required', 'Specify the approved vision models and request budget.')
        quality = record.quality or {'status': 'unknown'}
        if quality.get('status') != 'acceptable':
            raise AppError(422, 'poor_evidence', 'Image quality requires recapture. Inspect image quality for details.')
        data = self.storage.get(evidence_object_key(self.repository, record))
        if hashlib.sha256(data).hexdigest() != record.sha256:
            raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')
        dimensions = image_dimensions(data)
        if not dimensions:
            raise AppError(422, 'invalid_image', 'Image cannot be decoded.')
        cache_payload = [str(session_id), str(record.evidence.id), record.sha256,
                         options.model_dump(mode='json', exclude={'record_candidates'}),
                         PROMPT_VERSION, self.settings.enable_local_ocr, self.settings.tesseract_languages,
                         self.settings.tesseract_data_dir, self.settings.tesseract_executable,
                         self.settings.enable_live_vision, self.settings.ai_mode,
                         self.settings.gemini_vision_model, self.settings.openai_vision_model,
                         self.settings.groq_vision_model, self.settings.enable_paid_llm,
                         self.settings.provider_free_tier_allowlist, self.settings.gemini_vision_billing,
                         self.settings.openai_vision_billing, self.settings.groq_vision_billing,
                         self.settings.llm_vision_order]
        key = hashlib.sha256(self.tasks._fingerprint(cache_payload).encode()).hexdigest()

        def process() -> ImageAnalysis:
            result = ImageAnalysis(id=record.evidence.id, source_id=record.evidence.id, quality=quality,
                                   ocr_status='disabled')
            if self.settings.enable_local_ocr:
                with self.obs.span('image.ocr', {}) as annotate:
                    try:
                        result.spans = self.ocr.extract(data, dimensions)
                        result.ocr_status = 'completed'
                        annotate({'outcome': 'success'})
                    except OCRUnavailable:
                        result.ocr_status = 'unavailable'
                        result.recommendations.append('Local OCR is unavailable. Configure local language data or enter values manually.')
                        annotate({'outcome': 'unavailable'})
            else:
                result.recommendations.append('Local OCR is disabled. Configure it or enter values manually.')
            found = list(local_candidates(result.spans, [specs[k] for k in options.field_keys]))
            values = [(f, v, u, ExtractionProvenance(evidence_id=record.evidence.id, method='ocr',
                       model=self.ocr.model, prompt_version='labelled-fields-v1', region=s.region,
                       ocr_confidence=s.confidence, recognized_text=redact(s.text)[0]), True) for f, v, u, s in found]
            missing = tuple(k for k in options.field_keys if k not in {f.key for f, *_ in values})
            if missing and options.allow_external:
                external_source(record, policy, 'image')
                if len(data) > 10_000_000:
                    result.recommendations.append('Image exceeds the external vision size limit. Recapture or enter values manually.')
                else:
                    with self.obs.span('vision.extract', {}) as annotate:
                        try:
                            clean = sanitize_image(data)
                            if len(clean) > 10_000_000:
                                raise AppError(422, 'privacy_policy', 'Prepared image exceeds the external limit. Use manual entry.')
                            route = RouteRequest(uuid4(), 'vision',
                                VisionInput(record.evidence.id, clean, 'image/png', missing),
                                (record.evidence.id,), consent=True, approved_scopes=permitted_scopes(self.router, policy, 'vision', approved),
                                max_attempts=options.max_external_calls)
                            response = asyncio.run(self.router.route(route, VisionExtraction))
                            extracted = VisionExtraction.model_validate(response.value.model_dump())
                            result.trace_id, result.provider = response.trace_id, response.scope.provider
                            result.vision_mode = 'mock' if self.settings.ai_mode == 'mock' else 'live'
                            result.latency_ms, result.attempts = response.latency_ms, response.attempts
                            if response.usage:
                                result.usage = ImageUsage(**vars(response.usage))
                            for candidate in extracted.candidates:
                                reject_sensitive(candidate.value, candidate.unit)
                                if candidate.source_id != str(record.evidence.id) or candidate.field_key not in missing:
                                    raise AppError(503, 'invalid_output', 'Image source could not be verified.')
                                values.append((specs[candidate.field_key], candidate.value, candidate.unit,
                                    ExtractionProvenance(evidence_id=record.evidence.id, method='vision',
                                        model=response.scope.model, prompt_version=PROMPT_VERSION),
                                    candidate.uncertain))
                            annotate({'outcome': 'success'})
                        except ProviderUnavailable:
                            result.recommendations.append('Vision providers are unavailable. Enter missing values manually.')
                            annotate({'outcome': 'unavailable'})
            for field, value, unit, provenance, uncertain in values:
                reject_sensitive(value, unit)
                normalized = normalize(value, unit, field)
                if normalized.error or not isinstance(normalized.value, (str, float, int)):
                    continue
                observation = ObservationInput(field_key=field.key, raw_value=value, unit=unit,
                    context=options.context, sources=(Source(evidence_id=record.evidence.id, modality='image'),))
                candidate = ImageCandidate(observation=observation, normalized_value=normalized.value,
                    normalized_unit=normalized.unit, provenance=provenance, uncertain=uncertain)
                result.candidates.append(candidate)
            if set(options.field_keys) - {c.observation.field_key for c in result.candidates}:
                result.recommendations.append('Confirm missing or unclear values manually, or recapture the image.')
            result.spans = [s.model_copy(update={'text': redact(s.text)[0]}) for s in result.spans]
            if not result.candidates:
                raise _Uncached(result)
            return result

        try:
            result = self.tasks.once(actor, 'imageAnalysis', key, cache_payload, process)
        except _Uncached as exc:
            return exc.result
        if options.record_candidates:
            for candidate in result.candidates:
                field_key = candidate.observation.field_key
                try:
                    saved = self.intelligence.record(actor, session_id, candidate.observation,
                        'image:' + key + ':' + field_key, candidate.provenance)
                    candidate.observation_id = saved.id
                except AppError as exc:
                    if exc.code != 'prerequisite_required':
                        raise
                    result.recommendations.append('Complete prerequisites for ' + field_key + ' first.')
        return result
