from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel

from app.schemas.tasks import Evidence, Order, Profile, Session, Template

T = TypeVar('T', bound=BaseModel)


@dataclass(frozen=True)
class OrderRecord:
    order: Order
    created_by: UUID
    priority: str
    due_at: datetime | None


@dataclass(frozen=True)
class EvidenceRecord:
    evidence: Evidence
    object_key: str
    sha256: str
    mime: str
    size_bytes: int
    actor_id: UUID
    idempotency_key: str


class TaskRepository(Protocol):
    def ready(self) -> bool: ...
    def transaction(self) -> AbstractContextManager: ...
    def profile(self, user_id: UUID) -> Profile | None: ...
    def templates(self) -> list[Template]: ...
    def orders(self) -> list[OrderRecord]: ...
    def order(self, order_id: UUID) -> OrderRecord | None: ...
    def save_order(self, record: OrderRecord, actor_id: UUID) -> None: ...
    def session(self, session_id: UUID) -> Session | None: ...
    def session_for_order(self, order_id: UUID) -> Session | None: ...
    def save_session(self, session: Session) -> None: ...
    def evidence(self, evidence_id: UUID) -> EvidenceRecord | None: ...
    def save_evidence(self, record: EvidenceRecord) -> None: ...
    def append_audit(self, actor_id: UUID, action: str, references: dict) -> None: ...
    def once(self, scope: tuple[str, str, str], fingerprint: str, action: Callable[[], T]) -> T: ...
