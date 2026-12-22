import hashlib
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.models.persistence import (Base, SCHEMA, AssignmentRow, AuditRow, EvidenceRow, IdempotencyRow, OrderRow, ReportRow, ReviewRow,
                                    ObservationRow, ProfileRow, SessionRow, SnapshotRow, TemplateRow)
from app.reports.schemas import AuditReference, Report, ReviewResult
from app.intelligence.schemas import Observation, Snapshot
from app.repositories.base import EvidenceRecord, OrderRecord
from app.schemas.tasks import Evidence, Order, Profile, Session as TaskSession, Template


class PostgresTaskRepository:
    def __init__(self, factory: sessionmaker[Session], allow_simulated: bool = False):
        self.factory = factory
        self.allow_simulated = allow_simulated
        self._current: ContextVar[Session | None] = ContextVar('pramaan_session', default=None)
        self._writing: ContextVar[bool] = ContextVar('pramaan_writing', default=False)

    def ready(self) -> bool:
        try:
            with self._db() as db:
                db.execute(select(ProfileRow.id).limit(1))
                tables = set(db.scalars(text(
                    'SELECT table_name FROM information_schema.tables WHERE table_schema = :schema'
                ), {'schema': SCHEMA}))
                required = {table.name for table in Base.metadata.tables.values() if table.schema == SCHEMA}
                return required <= tables
        except SQLAlchemyError:
            return False

    @contextmanager
    def transaction(self):
        if self._current.get() is not None:
            yield
            return
        with self.factory.begin() as db:
            token = self._current.set(db)
            try:
                yield
            finally:
                self._current.reset(token)

    @contextmanager
    def _db(self):
        current = self._current.get()
        if current is not None:
            yield current
        else:
            with self.factory() as db:
                yield db

    def profile(self, user_id: UUID) -> Profile | None:
        with self._db() as db:
            row = db.get(ProfileRow, user_id)
            return Profile(id=row.id, role=row.role, display_name=row.display_name) if row else None

    def templates(self) -> list[Template]:
        with self._db() as db:
            visible = or_(TemplateRow.approved.is_(True), TemplateRow.simulated.is_(True)) if self.allow_simulated else TemplateRow.approved.is_(True)
            rows = db.scalars(select(TemplateRow).where(visible).order_by(TemplateRow.id)).all()
            return [Template(id=r.id, version=r.version, name=r.name, simulated=r.simulated, fields=r.fields,
                             rules=r.rules, actions=r.actions) for r in rows if self.allow_simulated or not r.simulated]

    @staticmethod
    def _active_assignment(db: Session, order_id: UUID) -> AssignmentRow | None:
        return db.scalar(select(AssignmentRow).where(AssignmentRow.order_id == order_id, AssignmentRow.active.is_(True)))

    def _record(self, db: Session, row: OrderRow) -> OrderRecord:
        assignment = self._active_assignment(db, row.id)
        order = Order(id=row.id, template_id=row.template_id, site=row.site, status=row.status,
                      worker_id=assignment.worker_id if assignment else None, reviewer_id=row.reviewer_id,
                      revision=row.revision)
        return OrderRecord(order, row.created_by, row.priority, row.due_at)

    def orders(self) -> list[OrderRecord]:
        with self._db() as db:
            return [self._record(db, row) for row in db.scalars(select(OrderRow).order_by(OrderRow.id))]

    def order(self, order_id: UUID) -> OrderRecord | None:
        with self._db() as db:
            query = select(OrderRow).where(OrderRow.id == order_id)
            if self._writing.get():
                query = query.with_for_update()
            row = db.scalar(query)
            return self._record(db, row) if row else None

    def save_order(self, record: OrderRecord, actor_id: UUID) -> None:
        with self._db() as db:
            order = record.order
            row = db.get(OrderRow, order.id)
            if row is None:
                row = OrderRow(id=order.id, template_id=order.template_id, created_by=record.created_by,
                               site=order.site, priority=record.priority, due_at=record.due_at,
                               status=order.status, revision=order.revision, reviewer_id=order.reviewer_id)
                db.add(row)
                db.flush()
            else:
                row.status, row.revision, row.reviewer_id = order.status, order.revision, order.reviewer_id
            assignment = self._active_assignment(db, order.id)
            if order.worker_id and (assignment is None or assignment.worker_id != order.worker_id):
                if assignment:
                    assignment.active = False
                    db.flush()
                db.add(AssignmentRow(id=uuid4(), order_id=order.id, worker_id=order.worker_id,
                                     assigned_by=actor_id, active=True))

    @staticmethod
    def _session(row: SessionRow | None) -> TaskSession | None:
        if not row:
            return None
        return TaskSession(id=row.id, order_id=row.order_id, status=row.status, revision=row.revision,
                           completed=row.completed, required=row.required, next_action=row.next_action, issues=row.issues)

    def session(self, session_id: UUID) -> TaskSession | None:
        with self._db() as db:
            return self._session(db.get(SessionRow, session_id))

    def lock_session(self, session_id: UUID) -> TaskSession | None:
        with self._db() as db:
            return self._session(db.scalar(select(SessionRow).where(SessionRow.id == session_id).with_for_update()))

    def observations(self, session_id: UUID) -> list[Observation]:
        with self._db() as db:
            rows = db.scalars(select(ObservationRow).where(ObservationRow.session_id == session_id)
                              .order_by(ObservationRow.field_key, ObservationRow.revision))
            return [Observation.model_validate(row.payload) for row in rows]

    def save_observation(self, session_id: UUID, observation: Observation) -> None:
        with self._db() as db:
            db.add(ObservationRow(id=observation.id, session_id=session_id, field_key=observation.field_key,
                revision=observation.revision, supersedes_id=observation.supersedes_id,
                payload=observation.model_dump(mode='json')))

    def save_snapshot(self, session_id: UUID, revision: int, snapshot: Snapshot) -> None:
        with self._db() as db:
            db.flush()
            db.add(SnapshotRow(session_id=session_id, revision=revision, payload=snapshot.model_dump(mode='json')))

    def snapshot(self, session_id: UUID, revision: int) -> Snapshot | None:
        with self._db() as db:
            row = db.get(SnapshotRow, (session_id, revision))
            return Snapshot.model_validate(row.payload) if row else None

    def session_evidence(self, session_id: UUID) -> list[EvidenceRecord]:
        with self._db() as db:
            ids = list(db.scalars(select(EvidenceRow.id).where(EvidenceRow.session_id == session_id)
                                  .order_by(EvidenceRow.id)))
            return [record for eid in ids if (record := self.evidence(eid)) is not None]

    def audit_references(self, ids: set[UUID]) -> list[AuditReference]:
        values = [str(i) for i in ids]
        with self._db() as db:
            rows = db.scalars(select(AuditRow).where(or_(
                *(AuditRow.references[k].as_string().in_(values) for k in ('resource_id', 'session_id', 'order_id'))
            )).order_by(AuditRow.created_at, AuditRow.id))
            return [AuditReference(id=r.id, actor_id=r.actor_id, action=r.action, created_at=r.created_at,
                references={k: v for k, v in r.references.items()
                            if k in {'resource_id', 'session_id', 'order_id'} and v in values}) for r in rows]

    def reports(self, session_id: UUID) -> list[Report]:
        with self._db() as db:
            rows = db.scalars(select(ReportRow).where(ReportRow.session_id == session_id).order_by(ReportRow.version))
            return [Report.model_validate(r.payload) for r in rows]

    def report(self, report_id: UUID) -> Report | None:
        with self._db() as db:
            row = db.get(ReportRow, report_id)
            return Report.model_validate(row.payload) if row else None

    def save_report(self, report: Report) -> None:
        with self._db() as db:
            db.add(ReportRow(id=report.id, session_id=report.session_id, version=report.version,
                             payload=report.model_dump(mode='json')))
            db.flush()

    def review(self, report_id: UUID) -> ReviewResult | None:
        with self._db() as db:
            row = db.scalar(select(ReviewRow).where(ReviewRow.report_id == report_id))
            return ReviewResult.model_validate(row.payload) if row else None

    def save_review(self, review: ReviewResult) -> None:
        with self._db() as db:
            db.add(ReviewRow(id=review.id, report_id=review.report_id, session_id=review.session_id,
                             reviewer_id=review.reviewer_id, payload=review.model_dump(mode='json')))
            db.flush()

    def session_for_order(self, order_id: UUID) -> TaskSession | None:
        with self._db() as db:
            return self._session(db.scalar(select(SessionRow).where(SessionRow.order_id == order_id)))

    def save_session(self, session: TaskSession) -> None:
        with self._db() as db:
            assignment = self._active_assignment(db, session.order_id)
            if not assignment:
                raise AppError(409, 'invalid_state', 'An assigned worker is required.')
            values = session.model_dump(mode='json')
            values.update(id=session.id, order_id=session.order_id, worker_id=assignment.worker_id)
            row = db.get(SessionRow, session.id)
            if row is None:
                db.add(SessionRow(**values))
            else:
                for key in ('status', 'revision', 'completed', 'required', 'next_action', 'issues'):
                    setattr(row, key, values[key])

    def evidence(self, evidence_id: UUID) -> EvidenceRecord | None:
        with self._db() as db:
            row = db.get(EvidenceRow, evidence_id)
            if not row:
                return None
            evidence = Evidence(id=row.id, session_id=row.session_id, modality=row.modality, status=row.status)
            return EvidenceRecord(evidence, row.object_key, row.sha256, row.mime, row.size_bytes, row.actor_id, row.idempotency_key, row.quality)

    def image_by_hash(self, session_id: UUID, digest: str) -> EvidenceRecord | None:
        with self._db() as db:
            row = db.scalar(select(EvidenceRow.id).where(EvidenceRow.session_id == session_id,
                EvidenceRow.modality == 'image', EvidenceRow.sha256 == digest)
                .order_by(EvidenceRow.created_at, EvidenceRow.id).limit(1))
            return self.evidence(row) if row else None

    def document_by_hash(self, session_id: UUID, digest: str) -> EvidenceRecord | None:
        with self._db() as db:
            row = db.scalar(select(EvidenceRow.id).where(EvidenceRow.session_id == session_id,
                EvidenceRow.modality == 'document', EvidenceRow.sha256 == digest)
                .order_by(EvidenceRow.created_at, EvidenceRow.id).limit(1))
            return self.evidence(row) if row else None

    def document_processed(self, document_id: UUID) -> bool:
        with self._db() as db:
            return db.scalar(select(IdempotencyRow.key).where(IdempotencyRow.operation == 'documentAnalysis',
                IdempotencyRow.response['id'].as_string() == str(document_id)).limit(1)) is not None

    def save_evidence(self, record: EvidenceRecord) -> None:
        with self._db() as db:
            db.add(EvidenceRow(id=record.evidence.id, session_id=record.evidence.session_id,
                               actor_id=record.actor_id, modality=record.evidence.modality, status=record.evidence.status,
                               object_key=record.object_key, sha256=record.sha256, mime=record.mime,
                               size_bytes=record.size_bytes, idempotency_key=record.idempotency_key, quality=record.quality))

    def append_audit(self, actor_id: UUID, action: str, references: dict) -> None:
        with self._db() as db:
            db.add(AuditRow(id=uuid4(), actor_id=actor_id, action=action, references=references))

    def once(self, scope, fingerprint, action):
        actor, operation, key = scope
        lock = int.from_bytes(hashlib.sha256('\0'.join(scope).encode()).digest()[:8], 'big', signed=True)
        with self.transaction(), self._db() as db:
            db.execute(select(func.pg_advisory_xact_lock(lock)))
            identity = (UUID(actor), operation, key)
            previous = db.get(IdempotencyRow, identity)
            if previous:
                if previous.fingerprint != fingerprint:
                    raise AppError(409, 'idempotency_conflict', 'Idempotency key was used with a different request.')
                if operation == 'imageAnalysis':
                    from app.services.vision import ImageAnalysis
                    return ImageAnalysis.model_validate(previous.response)
                if operation == 'documentAnalysis':
                    from app.services.documents import DocumentAnalysis
                    return DocumentAnalysis.model_validate(previous.response)
                if operation == 'workflowEvent':
                    from app.orchestration.state import WorkflowResult
                    return WorkflowResult.model_validate(previous.response)
                if operation == 'submitReport':
                    return Report.model_validate(previous.response)
                if operation == 'reviewReport':
                    return ReviewResult.model_validate(previous.response)
                model = {'createOrder': Order, 'assignOrder': Order, 'assignReviewer': Order, 'startSession': TaskSession,
                         'uploadEvidence': Evidence, 'textEvidence': Evidence, 'speechTranscribe': Evidence,
                         'recordObservation': Observation, 'confirmObservation': TaskSession,
                         'escalateSession': TaskSession}[operation]
                return model.model_validate(previous.response)
            token = self._writing.set(True)
            try:
                result = action()
                db.add(IdempotencyRow(actor_id=UUID(actor), operation=operation, key=key,
                                      fingerprint=fingerprint, response=result.model_dump(mode='json')))
                db.flush()
                return result
            finally:
                self._writing.reset(token)
