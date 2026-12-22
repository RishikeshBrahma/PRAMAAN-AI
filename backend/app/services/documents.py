"""Local-first document analysis using existing routing and intelligence services."""
import asyncio
import hashlib
import math
import re
import time
from typing import Literal
from uuid import UUID, uuid4, uuid5

import pymupdf
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.ai.observability import observed
from app.ai.documents.pdf import PageResult, extract_pages
from app.ai.providers.health import Scope
from app.ai.providers.router import ProviderRouter, ProviderUnavailable, RouteRequest
from app.ai.providers.text import TextExtraction, TextInput, TextSource
from app.ai.vision.ocr import OCR, OCRSpan
from app.core.config import Settings
from app.core.errors import AppError
from app.intelligence.normalization import normalize
from app.intelligence.schemas import Context, ExtractionProvenance, ObservationInput, Source
from app.repositories.base import TaskRepository
from app.privacy import external_source, permitted_scopes, redact, reject_sensitive, scoped_text, session_policy, source_fields
from app.schemas.tasks import Profile
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService
from app.services.vision import local_candidates
from app.storage.private import EvidenceStorage, evidence_object_key


UNIT_WORDS = {
    'm': ('meter', 'meters', 'metre', 'metres'),
    'cm': ('centimeter', 'centimeters', 'centimetre', 'centimetres'),
    'mm': ('millimeter', 'millimeters', 'millimetre', 'millimetres'),
    'km': ('kilometer', 'kilometers', 'kilometre', 'kilometres'),
    'ft': ('foot', 'feet'), 'in': ('inch', 'inches'),
    'kg': ('kilogram', 'kilograms'), 'g': ('gram', 'grams'),
    's': ('second', 'seconds'), 'min': ('minute', 'minutes'), 'h': ('hour', 'hours'),
    'kWh': (), 'Wh': (), 'm ** 2': ('square meters', 'square metres'),
    'cm ** 2': ('square centimeters', 'square centimetres'),
}


def grounded_value(value: str | float | int | None, unit: str | None, text: str) -> bool:
    """Require a literal value and, for measurements, an adjacent explicit unit."""
    if isinstance(value, str):
        return bool(value.strip()) and ' '.join(value.casefold().split()) in ' '.join(text.casefold().split()) and unit is None
    if value is None or isinstance(value, bool) or not math.isfinite(value):
        return False
    for match in re.finditer(r'(?<![\w.])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?![\d.])', text):
        try:
            if float(match.group()) != value:
                continue
        except ValueError:
            continue
        if unit is None:
            return True
        names = (unit, *UNIT_WORDS.get(unit, ()))
        suffix = text[match.end():]
        if any(re.match(r'\s*' + re.escape(name) + r'(?!\w)', suffix, re.IGNORECASE) for name in names):
            return True
    return False


class ApprovedDocumentModel(BaseModel):
    model_config = ConfigDict(extra='forbid')
    provider: Literal['gemini', 'openai', 'groq']
    model: str = Field(min_length=1, max_length=80)


class DocumentOptions(BaseModel):
    model_config = ConfigDict(extra='forbid')
    field_keys: list[str] = Field(min_length=1, max_length=100)
    context: Context = Field(default_factory=Context)
    allow_external: StrictBool = False
    approved_models: list[ApprovedDocumentModel] = Field(default_factory=list, max_length=3)
    max_external_calls: int = Field(default=1, ge=1, le=3)
    record_candidates: StrictBool = False


class DocumentCandidate(BaseModel):
    observation: ObservationInput
    normalized_value: str | float | int | None
    normalized_unit: str | None
    provenance: ExtractionProvenance
    uncertain: bool
    observation_id: UUID | None = None


class DocumentAnalysis(BaseModel):
    id: UUID
    pages: list[PageResult] = Field(repr=False)
    candidates: list[DocumentCandidate] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    ambiguous_fields: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    trace_id: UUID | None = None
    provider: str | None = None
    attempts: int | None = None
    latency_ms: float | None = None
    execution_mode: Literal['mock', 'live'] | None = None


class _Uncached(Exception):
    def __init__(self, result):
        self.result = result


class DocumentService:
    def __init__(self, repository: TaskRepository, tasks: TaskService, intelligence: IntelligenceService,
                 storage: EvidenceStorage, router: ProviderRouter, ocr: OCR, settings: Settings):
        self.repository, self.tasks, self.intelligence = repository, tasks, intelligence
        self.storage, self.router, self.ocr, self.settings = storage, router, ocr, settings
        self.obs = intelligence.observability

    def _record(self, session_id: UUID, document_id: UUID):
        record = self.repository.evidence(document_id)
        if not record or record.evidence.session_id != session_id or record.evidence.modality != 'document':
            raise AppError(404, 'not_found', 'Document evidence not found.')
        return record

    def status(self, actor: Profile, session_id: UUID, document_id: UUID) -> dict:
        self.tasks.get_session(actor, session_id)
        record = self._record(session_id, document_id)
        original_id = UUID((record.quality or {}).get('duplicate_of', str(document_id)))
        return {**(record.quality or {'status': 'unknown'}), 'processing_status':
                'completed' if self.repository.document_processed(original_id) else 'validated'}

    def original(self, actor: Profile, session_id: UUID, document_id: UUID) -> bytes:
        self.tasks.get_session(actor, session_id)
        record = self._record(session_id, document_id)
        data = self.storage.get(evidence_object_key(self.repository, record))
        if hashlib.sha256(data).hexdigest() != record.sha256:
            raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')
        with self.repository.transaction():
            self.repository.append_audit(actor.id, 'readDocument', {'resource_id': str(document_id),
                                                                    'session_id': str(session_id)})
        return data

    @observed('document.process')
    def analyze(self, actor: Profile, session_id: UUID, document_id: UUID,
                options: DocumentOptions) -> DocumentAnalysis:
        session = self.tasks.require_worker_session(actor, session_id)
        reject_sensitive(*options.context.model_dump().values())
        record = self._record(session_id, document_id)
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
        policy.fields(options.field_keys, 'document')
        source_fields(record, options.field_keys)
        if len(set(options.field_keys)) != len(options.field_keys) or not set(options.field_keys) <= specs.keys():
            raise AppError(422, 'unknown_field', 'Select unique required fields from the task template.')
        try:
            approved = tuple(Scope(m.provider, m.model, 'text') for m in options.approved_models)
        except ValueError:
            raise AppError(422, 'invalid_approval', 'Approved document models are invalid.') from None
        if options.allow_external and (not approved or len(set(approved)) != len(approved)):
            raise AppError(422, 'approval_required', 'Specify approved models and a request budget.')
        data = self.storage.get(evidence_object_key(self.repository, record))
        if hashlib.sha256(data).hexdigest() != record.sha256:
            raise AppError(503, 'evidence_integrity', 'Evidence integrity could not be verified.')
        cache_payload = [str(session_id), str(record.evidence.id), record.sha256,
            options.model_dump(mode='json', exclude={'record_candidates'}), 'document-v1',
            self.settings.enable_local_ocr, self.settings.tesseract_languages,
            self.settings.tesseract_executable, self.settings.tesseract_data_dir,
            self.settings.pdf_max_pages, self.settings.pdf_render_dpi, self.settings.pdf_max_render_pixels,
            self.settings.pdf_processing_seconds, self.settings.ai_mode, self.settings.enable_live_llm,
            self.settings.groq_text_model, self.settings.gemini_text_model, self.settings.openai_text_model,
            self.settings.groq_text_billing, self.settings.gemini_text_billing, self.settings.openai_text_billing,
            self.settings.enable_paid_llm, self.settings.provider_free_tier_allowlist, self.settings.llm_text_order]
        key = self.tasks._fingerprint(cache_payload)

        def process() -> DocumentAnalysis:
            started = time.monotonic()
            with self.obs.span('document.extract', {}) as annotate:
                pages = extract_pages(data, self.settings, self.ocr)
                result = DocumentAnalysis(id=record.evidence.id, pages=[p.model_copy(update={
                    'spans': [s.model_copy(update={'text': redact(s.text)[0]}) for s in p.spans]}) for p in pages])
                values = {}
                ambiguous = set()
                for field_key in options.field_keys:
                    matches = []
                    for page in pages:
                        for span in page.spans:
                            # Reuse the explicit label and unit parser used by image OCR.
                            for field, value, unit, _ in local_candidates([OCRSpan(text=span.text)], [specs[field_key]]):
                                normalized = normalize(value, unit, field)
                                matches.append((value, unit, normalized.value, page, span))
                    if not matches:
                        continue
                    baseline = matches[0][2]
                    for _, _, other, _, _ in matches[1:]:
                        equal = (math.isclose(baseline, other, rel_tol=0, abs_tol=specs[field_key].tolerance)
                            if isinstance(baseline, (float, int)) and isinstance(other, (float, int)) else baseline == other)
                        if not equal:
                            ambiguous.add(field_key)
                    if field_key in ambiguous:
                        continue
                    value, unit, _, page, span = matches[0]
                    provenance = ExtractionProvenance(evidence_id=record.evidence.id, method=span.method,
                        model=self.ocr.model if span.method == 'pdf_ocr' else 'pymupdf-' + pymupdf.VersionBind,
                        prompt_version='labelled-fields-v1', recognized_text=redact(span.text)[0],
                        page_number=page.page_number, page_region=span.region, ocr_confidence=span.confidence)
                    values[field_key] = (value, unit, provenance, True)
                missing = tuple(k for k in options.field_keys if k not in values and k not in ambiguous)
                failed = False
                incomplete = any(p.status in {'needs_ocr', 'ocr_unavailable', 'limited'} for p in pages)
                if missing and options.allow_external and not incomplete:
                    external_source(record, policy, 'document')
                    sources = tuple(TextSource(id=uuid5(record.evidence.id, f'page:{p.page_number}'),
                        text=scoped_text('\n'.join(s.text for s in p.spans), missing), locator=f'page:{p.page_number}')
                        for p in pages if scoped_text('\n'.join(s.text for s in p.spans), missing))
                    if (not sources or len(sources) > 20 or sum(len(s.text) for s in sources) > 32000
                            or any(len('\n'.join(s.text for s in p.spans)) > 16000 for p in pages)):
                        result.recommendations.append('Document exceeds the external text budget or has no readable text.')
                        failed = True
                    else:
                        try:
                            content = TextInput(sources=sources, field_keys=missing)
                            response = asyncio.run(self.router.route(RouteRequest(uuid4(), 'text',
                                content, tuple(s.id for s in sources), consent=True,
                                approved_scopes=permitted_scopes(self.router, policy, 'text', approved),
                                max_attempts=options.max_external_calls), TextExtraction))
                            extracted = TextExtraction.model_validate(response.value.model_dump())
                            by_id = {str(s.id): s.locator for s in sources if s.locator is not None}
                            source_text = {str(s.id): s.text for s in sources}
                            seen = set()
                            for candidate in extracted.candidates:
                                reject_sensitive(candidate.value, candidate.unit)
                                if (candidate.field_key not in missing or candidate.source_id not in by_id
                                        or candidate.locator != by_id[candidate.source_id]
                                        or candidate.field_key in seen or not grounded_value(
                                            candidate.value, candidate.unit, source_text[candidate.source_id])):
                                    raise AppError(503, 'invalid_output', 'Document source could not be verified.')
                                seen.add(candidate.field_key)
                                page_number = int(by_id[candidate.source_id].split(':')[1])
                                provenance = ExtractionProvenance(evidence_id=record.evidence.id, method='document_llm',
                                    model=response.scope.model, prompt_version='text-extraction-v1', page_number=page_number)
                                values[candidate.field_key] = (candidate.value, candidate.unit, provenance, candidate.uncertain)
                            result.trace_id, result.provider = response.trace_id, response.scope.provider
                            result.attempts, result.latency_ms = response.attempts, response.latency_ms
                            result.execution_mode = 'mock' if self.settings.ai_mode == 'mock' else 'live'
                        except ProviderUnavailable:
                            result.recommendations.append('Document extraction providers are unavailable.')
                            failed = True
                for field_key in options.field_keys:
                    if field_key not in values:
                        continue
                    value, unit, provenance, uncertain = values[field_key]
                    reject_sensitive(value, unit)
                    normalized = normalize(value, unit, specs[field_key])
                    if normalized.error or not isinstance(normalized.value, (str, float, int)):
                        continue
                    observation = ObservationInput(field_key=field_key, raw_value=value, unit=unit,
                        context=options.context, sources=(Source(evidence_id=record.evidence.id, modality='document',
                                                              locator=f'page:{provenance.page_number}'),))
                    result.candidates.append(DocumentCandidate(observation=observation,
                        normalized_value=normalized.value, normalized_unit=normalized.unit,
                        provenance=provenance, uncertain=uncertain))
                result.ambiguous_fields = sorted(ambiguous)
                result.missing_fields = [k for k in options.field_keys if k not in {c.observation.field_key for c in result.candidates}]
                if result.missing_fields:
                    result.recommendations.append('Clarify missing or ambiguous fields using the original document.')
                if incomplete:
                    result.recommendations.append('Some pages need OCR or exceeded processing limits.')
                annotate({'outcome': 'unavailable' if failed or incomplete else 'success',
                          'pages': len(pages), 'ocr_pages': sum(p.status == 'ocr' for p in pages),
                          'duration_ms': (time.monotonic() - started) * 1000})
                if failed or incomplete:
                    raise _Uncached(result)
                return result

        try:
            result = self.tasks.once(actor, 'documentAnalysis', key, cache_payload, process)
        except _Uncached as exc:
            result = exc.result
        incomplete = any(p.status in {'needs_ocr', 'ocr_unavailable', 'limited'} for p in result.pages)
        if options.record_candidates and not incomplete:
            for candidate in result.candidates:
                try:
                    saved = self.intelligence.record(actor, session_id, candidate.observation,
                        'document:' + key + ':' + candidate.observation.field_key, candidate.provenance)
                    candidate.observation_id = saved.id
                except AppError as exc:
                    if exc.code != 'prerequisite_required':
                        raise
                    result.recommendations.append('Complete prerequisites for ' + candidate.observation.field_key + ' first.')
        return result
