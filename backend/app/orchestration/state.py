"""Per-request state. Durable state lives in the existing repositories."""
from typing import Annotated, Literal, TypedDict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from app.intelligence.schemas import Confirmation, ObservationInput
from app.schemas.tasks import Profile, Session
from app.services.documents import DocumentOptions
from app.services.speech import ExtractSpeech, ExtractText, SpeechOptions
from app.services.vision import ImageOptions


class Command(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class WorkflowResume(Command):
    kind: Literal['resume']


class WorkflowInterrupt(Command):
    kind: Literal['interrupt']


class WorkflowTranscribe(Command):
    kind: Literal['transcribe']
    audio_id: UUID
    options: SpeechOptions


class WorkflowSpeech(Command):
    kind: Literal['speech']
    options: ExtractSpeech


class WorkflowText(Command):
    kind: Literal['text']
    options: ExtractText


class WorkflowImage(Command):
    kind: Literal['image']
    image_id: UUID
    options: ImageOptions


class WorkflowDocument(Command):
    kind: Literal['document']
    document_id: UUID
    options: DocumentOptions


class WorkflowRecord(Command):
    kind: Literal['record']
    observation: ObservationInput


class WorkflowConfirm(Command):
    kind: Literal['confirm']
    confirmation: Confirmation


class WorkflowEscalate(Command):
    kind: Literal['escalate']
    expected_revision: int = Field(ge=1)
    reason: Literal['outside_authority', 'unresolved_evidence']


WorkflowCommand = Annotated[
    WorkflowResume | WorkflowTranscribe | WorkflowSpeech | WorkflowText | WorkflowImage |
    WorkflowDocument | WorkflowRecord | WorkflowConfirm | WorkflowEscalate | WorkflowInterrupt, Field(discriminator='kind')]
Outcome = Literal['awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict', 'candidates',
                  'escalated', 'ready_for_review', 'interrupted', 'submitted', 'reviewed', 'rework_requested']


class WorkflowResult(BaseModel):
    id: UUID
    session: Session
    outcome: Outcome
    result: dict[str, JsonValue] | None = None
    error_code: Literal['provider_unavailable', 'workflow_deadline', 'user_interrupted'] | None = None


class WorkflowState(TypedDict, total=False):
    session_id: UUID
    actor: Profile
    command: WorkflowCommand
    key: str
    deadline: float
    session: Session
    result: dict[str, JsonValue] | None
    outcome: Outcome
    error_code: Literal['provider_unavailable', 'workflow_deadline', 'user_interrupted'] | None
