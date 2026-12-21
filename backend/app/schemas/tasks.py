from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

Role = Literal['admin', 'supervisor', 'worker', 'expert']
Priority = Literal['low', 'medium', 'high']


class Health(BaseModel):
    status: str
    mode: str


class Profile(BaseModel):
    id: UUID
    role: Role
    display_name: str | None = None


class Action(BaseModel):
    type: Literal['ask', 'confirm', 'recapture', 'request_document', 'escalate', 'submit']
    instruction: str
    field_key: str | None = None
    reason: str


class Template(BaseModel):
    id: UUID
    version: int
    name: str
    simulated: bool
    fields: list[dict[str, Any]]
    rules: list[dict[str, Any]]
    actions: list[dict[str, Any]]


class CreateOrder(BaseModel):
    template_id: UUID
    site: str = Field(min_length=1, max_length=200)
    priority: Priority
    due_at: AwareDatetime | None = None


class Assign(BaseModel):
    worker_id: UUID


class AssignReviewer(BaseModel):
    reviewer_id: UUID


class Order(BaseModel):
    id: UUID
    template_id: UUID
    site: str
    status: str
    worker_id: UUID | None = None
    reviewer_id: UUID | None = None
    revision: int


class Session(BaseModel):
    id: UUID
    order_id: UUID
    status: str
    revision: int
    completed: int
    required: int
    next_action: Action | None = None
    issues: list[dict[str, Any]]


class Evidence(BaseModel):
    id: UUID
    session_id: UUID
    modality: Literal['audio', 'image', 'document', 'text']
    status: Literal['received', 'processing', 'processed', 'failed']
    error_code: str | None = None


class TextEvidence(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    field_keys: list[str] | None = Field(default=None, min_length=1, max_length=100)
    purpose: Literal['task_evidence', 'human_correction'] = 'task_evidence'
