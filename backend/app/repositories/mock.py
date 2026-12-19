from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from threading import RLock
from typing import TypeVar, cast
from uuid import UUID, uuid4

from pydantic import BaseModel

from app.core.errors import AppError
from app.repositories.base import EvidenceRecord, OrderRecord
from app.schemas.tasks import Profile, Session, Template
from app.intelligence.schemas import Observation, Snapshot
from app.reports.schemas import AuditReference, Report, ReviewResult
from app.task_packs.simulated.rectangle import rectangle

T = TypeVar('T', bound=BaseModel)


MOCK_USERS = {
    'admin': UUID(int=1),
    'supervisor': UUID(int=2),
    'worker': UUID(int=3),
    'expert': UUID(int=4),
    'other-worker': UUID(int=5),
    'other-supervisor': UUID(int=6),
}
MOCK_TEMPLATE_ID = UUID(int=100)


class InMemoryTaskRepository:
    """Process-local storage for Phase 2. Transactions serialize mutations."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._profiles = {
            uid: Profile(id=uid, role=('worker' if name == 'other-worker' else 'supervisor' if name == 'other-supervisor' else name), display_name=f'Synthetic {name}')
            for name, uid in MOCK_USERS.items()
        }
        self._templates = [Template(
            id=MOCK_TEMPLATE_ID, version=1, name='Synthetic workflow smoke fixture', simulated=True,
            fields=[{'key': 'sample_note', 'required': True}], rules=[],
            actions=[{'type': 'ask', 'field_key': 'sample_note', 'instruction': 'Provide the synthetic sample note.', 'reason': 'Required synthetic field'}],
        ), rectangle()]
        self._orders: dict[UUID, OrderRecord] = {}
        self._sessions: dict[UUID, Session] = {}
        self._evidence: dict[UUID, EvidenceRecord] = {}
        self._observations: dict[UUID, list[Observation]] = {}
        self._snapshots: dict[tuple[UUID, int], Snapshot] = {}
        self.audit_events: list[tuple[UUID, str, dict]] = []
        self._audit_refs: list[AuditReference] = []
        self._reports: dict[UUID, Report] = {}
        self._reviews: dict[UUID, ReviewResult] = {}
        self._requests: dict[tuple[str, str, str], tuple[str, BaseModel]] = {}

    def transaction(self) -> AbstractContextManager:
        return self._lock

    def ready(self) -> bool:
        return bool(self._templates)

    def profile(self, user_id: UUID) -> Profile | None:
        value = self._profiles.get(user_id)
        return value.model_copy(deep=True) if value else None

    def templates(self) -> list[Template]:
        return [value.model_copy(deep=True) for value in self._templates]

    def orders(self) -> list[OrderRecord]:
        return list(self._orders.values())

    def order(self, order_id: UUID) -> OrderRecord | None:
        return self._orders.get(order_id)

    def save_order(self, record: OrderRecord, actor_id: UUID) -> None:
        self._orders[record.order.id] = record

    def session(self, session_id: UUID) -> Session | None:
        value = self._sessions.get(session_id)
        return value.model_copy(deep=True) if value else None

    def session_for_order(self, order_id: UUID) -> Session | None:
        return next((s.model_copy(deep=True) for s in self._sessions.values() if s.order_id == order_id), None)

    def save_session(self, session: Session) -> None:
        self._sessions[session.id] = session.model_copy(deep=True)

    def lock_session(self, session_id: UUID) -> Session | None:
        return self.session(session_id)

    def observations(self, session_id: UUID) -> list[Observation]:
        return [o.model_copy(deep=True) for o in self._observations.get(session_id, [])]

    def save_observation(self, session_id: UUID, observation: Observation) -> None:
        self._observations.setdefault(session_id, []).append(observation.model_copy(deep=True))

    def save_snapshot(self, session_id: UUID, revision: int, snapshot: Snapshot) -> None:
        self._snapshots[session_id, revision] = snapshot.model_copy(deep=True)

    def snapshot(self, session_id: UUID, revision: int) -> Snapshot | None:
        value = self._snapshots.get((session_id, revision))
        return value.model_copy(deep=True) if value else None

    def session_evidence(self, session_id: UUID) -> list[EvidenceRecord]:
        return sorted((r for r in self._evidence.values() if r.evidence.session_id == session_id),
                      key=lambda r: str(r.evidence.id))

    def audit_references(self, ids: set[UUID]) -> list[AuditReference]:
        values = {str(i) for i in ids}
        return [a.model_copy(deep=True) for a in self._audit_refs if values.intersection(a.references.values())]

    def reports(self, session_id: UUID) -> list[Report]:
        return sorted((r.model_copy(deep=True) for r in self._reports.values() if r.session_id == session_id),
                      key=lambda r: r.version)

    def report(self, report_id: UUID) -> Report | None:
        value = self._reports.get(report_id)
        return value.model_copy(deep=True) if value else None

    def save_report(self, report: Report) -> None:
        if report.id in self._reports:
            raise ValueError('Duplicate report')
        self._reports[report.id] = report.model_copy(deep=True)

    def review(self, report_id: UUID) -> ReviewResult | None:
        value = self._reviews.get(report_id)
        return value.model_copy(deep=True) if value else None

    def save_review(self, review: ReviewResult) -> None:
        if review.report_id in self._reviews:
            raise ValueError('Duplicate review')
        self._reviews[review.report_id] = review.model_copy(deep=True)

    def evidence(self, evidence_id: UUID) -> EvidenceRecord | None:
        return self._evidence.get(evidence_id)

    def image_by_hash(self, session_id: UUID, digest: str) -> EvidenceRecord | None:
        return next((r for r in self._evidence.values() if r.evidence.session_id == session_id
                     and r.evidence.modality == 'image' and r.sha256 == digest), None)

    def document_by_hash(self, session_id: UUID, digest: str) -> EvidenceRecord | None:
        return next((r for r in self._evidence.values() if r.evidence.session_id == session_id
                     and r.evidence.modality == 'document' and r.sha256 == digest), None)

    def document_processed(self, document_id: UUID) -> bool:
        return any(scope[1] == 'documentAnalysis'
                   and getattr(result, 'id', None) == document_id for scope, (_, result) in self._requests.items())

    def save_evidence(self, record: EvidenceRecord) -> None:
        self._evidence[record.evidence.id] = record

    def append_audit(self, actor_id: UUID, action: str, references: dict) -> None:
        self.audit_events.append((actor_id, action, references))
        self._audit_refs.append(AuditReference(id=uuid4(), actor_id=actor_id, action=action, created_at=datetime.now(timezone.utc),
                                               references=references))

    def once(self, scope: tuple[str, str, str], fingerprint: str, action: Callable[[], T]) -> T:
        with self._lock:
            previous = self._requests.get(scope)
            if previous:
                if previous[0] != fingerprint:
                    raise AppError(409, 'idempotency_conflict', 'Idempotency key was used with a different request.')
                return cast(T, previous[1].model_copy(deep=True))
            result = action()
            self._requests[scope] = (fingerprint, result.model_copy(deep=True))
            return result
