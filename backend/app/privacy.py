"""Deterministic, conservative privacy controls for registered synthetic task packs."""
import re
import unicodedata
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import AppError
from app.intelligence.schemas import Modality


class TaskPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)
    version: str = 'synthetic-v2'
    purpose: str = 'Collect source-linked task observations for human review.'
    required: tuple[str, ...]
    optional: tuple[str, ...] = ()
    conditional: tuple[tuple[str, str], ...] = ()
    modalities: tuple[Modality, ...] = ('text', 'audio', 'image', 'document')
    prohibited: tuple[str, ...] = ('contact_details', 'government_identifiers', 'unrelated_personal_data')
    methods: tuple[str, ...] = ('manual', 'local', 'consented_external')
    providers: tuple[tuple[str, str], ...] = (('groq', 'text'), ('gemini', 'text'), ('openai', 'text'),
        ('freemodel', 'text'), ('groq', 'vision'), ('gemini', 'vision'), ('openai', 'vision'),
        ('sarvam', 'stt'), ('sarvam', 'tts'))
    retention: str = 'review_required'

    def require_method(self, method: str) -> None:
        if method not in self.methods:
            raise AppError(403, 'privacy_policy', 'This processing method is not permitted for the task.')

    def fields(self, selected: list[str] | tuple[str, ...], modality: Modality | None = None,
               completed: set[str] | None = None) -> None:
        allowed = set(self.required + self.optional + tuple(k for k, _ in self.conditional))
        if modality and modality not in self.modalities:
            raise AppError(422, 'privacy_policy', 'Evidence type is not permitted for this task.')
        if not selected or len(set(selected)) != len(selected) or not set(selected) <= allowed:
            raise AppError(422, 'unknown_field', 'Select unique permitted task fields.')
        if completed is not None and any(k in selected and prerequisite not in completed
                                         for k, prerequisite in self.conditional):
            raise AppError(422, 'privacy_policy', 'Conditional evidence is not required yet.')


POLICIES = {
    (UUID(int=100), 1): TaskPolicy(required=('sample_note',)),
    (UUID(int=101), 1): TaskPolicy(required=('length', 'width')),
}


def task_policy(template) -> TaskPolicy:
    policy = POLICIES.get((template.id, template.version))
    if not policy or not template.simulated:
        raise AppError(403, 'privacy_policy', 'This task has no approved data collection policy.')
    # Prevent a changed template from silently expanding a registered policy.
    actual = {f['key'] for f in template.fields}
    expected = set(policy.required + policy.optional + tuple(k for k, _ in policy.conditional))
    if actual != expected:
        raise AppError(403, 'privacy_policy', 'Task collection policy requires review.')
    if {f['key'] for f in template.fields if f.get('required', True)} != set(policy.required):
        raise AppError(403, 'privacy_policy', 'Task collection policy requires review.')
    return policy


def session_policy(repository, session):
    order = repository.order(session.order_id)
    template = next((t for t in repository.templates() if order and t.id == order.order.template_id), None)
    if template is None:
        raise AppError(409, 'template_unavailable', 'Task template is unavailable.')
    return task_policy(template)


def collection_fields(policy: TaskPolicy, selected: list[str] | None, modality: Modality,
                      completed: set[str], recorded: set[str], purpose: str) -> list[str]:
    if purpose not in {'task_evidence', 'human_correction'}:
        raise AppError(422, 'privacy_policy', 'Collection purpose is not permitted.')
    if selected is None:
        # Legacy requests are safe only when there is exactly one possible field.
        possible = policy.required + policy.optional + tuple(k for k, _ in policy.conditional)
        if purpose != 'task_evidence' or len(possible) != 1:
            raise AppError(422, 'field_selection_required', 'Select the task fields for this evidence.')
        selected = list(possible)
    policy.fields(selected, modality, completed)
    if purpose == 'human_correction':
        if not set(selected) <= recorded:
            raise AppError(422, 'privacy_policy', 'Correction requires selected fields with prior observations.')
    elif set(selected) & completed:
        raise AppError(409, 'field_complete', 'Use a correction purpose to replace a completed field.')
    return list(selected)


def permitted_scopes(router, policy: TaskPolicy, capability: str, approved=None):
    """Intersect consent with the task policy before the router considers fallback."""
    if 'consented_external' not in policy.methods:
        return ()
    return tuple(r.scope for r in router.registrations
                 if r.scope.capability == capability and (r.scope.provider, capability) in policy.providers
                 and (approved is None or r.scope in approved))


def source_fields(record, selected: list[str] | tuple[str, ...]) -> None:
    if (record.quality or {}).get('duplicate_of'):
        raise AppError(409, 'duplicate_evidence', 'Use the original evidence reference.')
    bound = (record.quality or {}).get('policy_fields')
    if bound is not None and not set(selected) <= set(bound):
        raise AppError(422, 'privacy_policy', 'Evidence was collected for different task fields.')


def external_source(record, policy: TaskPolicy, modality: Modality) -> None:
    if (record.quality or {}).get('duplicate_of'):
        raise AppError(409, 'duplicate_evidence', 'Use the original evidence reference.')
    bound = (record.quality or {}).get('policy_fields')
    if not bound or (record.quality or {}).get('policy_version') != policy.version:
        raise AppError(403, 'privacy_policy', 'This source lacks a collection policy. Use manual entry.')
    policy.fields(bound, modality)


def sanitize_image(data: bytes) -> bytes:
    # Re-encoding decoded pixels removes EXIF, GPS, comments and embedded thumbnails.
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is not None:
        ok, encoded = cv2.imencode('.png', image)
        if ok:
            return encoded.tobytes()
    raise AppError(422, 'invalid_image', 'Image cannot be prepared safely. Use a typed note.')


_PATTERNS = (
    ('email', re.compile(r'(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?!\w)')),
    ('pan', re.compile(r'(?<![A-Za-z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z0-9])', re.I)),
    ('aadhaar', re.compile(r'(?<![\w.])[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}(?!\w|\.\d)')),
    ('phone', re.compile(r'(?<![\w.])(?:\+91[ -]?)?[6-9][0-9]{4}[ -]?[0-9]{5}(?!\w|\.\d)')),
)


def redact(text: str) -> tuple[str, bool]:
    changed = False
    for category, pattern in _PATTERNS:
        # Decimal digit normalization preserves character offsets for replacement.
        view = ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
        matches = list(pattern.finditer(view))
        if matches:
            pieces, start = [], 0
            for match in matches:
                pieces.extend((text[start:match.start()], f'[REDACTED:{category}]'))
                start = match.end()
            text = ''.join(pieces) + text[start:]
            changed = True
    return text, changed


def reject_sensitive(*values: object) -> None:
    for value in values:
        if isinstance(value, str) and redact(value)[1]:
            raise AppError(422, 'sensitive_data', 'Remove personal identifiers and review the source before continuing.')
        if isinstance(value, dict):
            reject_sensitive(*value.keys(), *value.values())
        if isinstance(value, (list, tuple)):
            reject_sensitive(*value)


def scoped_text(text: str, fields: tuple[str, ...]) -> str:
    """Send labelled measurements only. Unmatched prose requires manual review."""
    labels = {'length': ('length', 'लंबाई', 'ଲମ୍ବ'), 'width': ('width', 'चौड़ाई', 'ପ୍ରସ୍ଥ')}
    units = ('millimetres', 'millimeters', 'centimetres', 'centimeters', 'kilometres', 'kilometers',
             'metres', 'meters', 'foot', 'feet', 'inches', 'mm', 'cm', 'km', 'ft', 'in', 'm')
    unit_pattern = '|'.join(re.escape(unit) for unit in units)
    patterns = [re.compile(r'(?<!\w)' + re.escape(label) +
                r'\s*(?:[:=]|\bis\b)\s*[+-]?(?:\d+(?:\.\d+)?|\.\d+)\s*(?:' + unit_pattern + r')(?!\w)', re.I)
                for key in fields for label in labels.get(key, ())]
    fragments = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            fragments.append(redact(match.group())[0])
            if len(fragments) >= 100:
                return '\n'.join(dict.fromkeys(fragments))[:16000]
    return '\n'.join(dict.fromkeys(fragments))[:16000]


def task_prompt(text: str, policy: TaskPolicy) -> bool:
    """Only bounded task prompts may be sent for synthesis."""
    fields = policy.required + policy.optional + tuple(k for k, _ in policy.conditional)
    return any(re.fullmatch(r'(?:confirm|record|provide|review) (?:the )?' + re.escape(k).replace('_', ' ') + r'\.?',
                            text.strip(), re.IGNORECASE) for k in fields)


class RetentionPolicy(BaseModel):
    """Review thresholds only. No deletion is authorized by reaching a threshold."""
    temporary_audio_days: int = Field(default=1, ge=0, le=30)
    temporary_files_days: int = Field(default=1, ge=0, le=30)
    rejected_upload_days: int = Field(default=0, ge=0, le=30)
    original_evidence_days: int = Field(default=365, ge=1)
    observations_days: int = Field(default=365, ge=1)
    dossiers_days: int = Field(default=365, ge=1)
    audit_days: int = Field(default=730, ge=1)
    traces_days: int = Field(default=14, ge=1)

    def review_due(self, category: Literal['temporary_audio', 'temporary_files', 'rejected_upload',
                   'original_evidence', 'observations', 'dossiers', 'audit', 'traces'],
                   created: datetime, now: datetime, *, hold: bool, referenced: bool) -> bool:
        if created.tzinfo is None or now.tzinfo is None:
            raise ValueError('Timezone-aware timestamps required')
        return not hold and not referenced and now >= created + timedelta(days=getattr(self, category + '_days'))
