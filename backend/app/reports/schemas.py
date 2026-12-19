from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.intelligence.schemas import Observation, Snapshot
from app.schemas.tasks import Session


class FrozenReportModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')


class EvidenceReference(FrozenReportModel):
    id: UUID
    modality: Literal['audio', 'image', 'document', 'text']
    sha256: str
    quality_status: str | None = None
    quality_signals: tuple[str, ...] = ()


class AuditReference(FrozenReportModel):
    id: UUID
    actor_id: UUID
    action: str
    created_at: datetime
    references: dict[str, str]


class TemplateReference(FrozenReportModel):
    id: UUID
    version: int
    name: str
    simulated: bool


class ReviewRemark(FrozenReportModel):
    text: str = Field(min_length=1, max_length=2000)
    observation_ids: tuple[UUID, ...] = Field(default=(), max_length=20)
    evidence_ids: tuple[UUID, ...] = Field(default=(), max_length=20)


ReviewOutcome = Literal['reviewed', 'rework_requested', 'escalated']


class ReviewResult(FrozenReportModel):
    id: UUID
    report_id: UUID
    session_id: UUID
    reviewer_id: UUID
    outcome: ReviewOutcome
    remarks: tuple[ReviewRemark, ...]
    created_at: datetime
    session_revision: int


class Report(FrozenReportModel):
    id: UUID
    session_id: UUID
    order_id: UUID
    version: int
    schema_version: Literal['1.0'] = '1.0'
    status: Literal['preview', 'submitted'] = 'submitted'
    complete: bool
    created_at: datetime
    worker_id: UUID
    reviewer_id: UUID | None
    template: TemplateReference
    session: Session
    observations: tuple[Observation, ...]
    evidence: tuple[EvidenceReference, ...]
    snapshot: Snapshot
    unresolved: tuple[str, ...]
    authority_limitations: tuple[str, ...]
    audit: tuple[AuditReference, ...]
    review: ReviewResult | None = None


class Submit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_revision: int = Field(ge=1)
    allow_unresolved: bool = False


class Review(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_revision: int = Field(ge=1)
    expected_session_revision: int = Field(ge=1)
    outcome: ReviewOutcome
    remarks: tuple[ReviewRemark, ...] = Field(min_length=1, max_length=50)
