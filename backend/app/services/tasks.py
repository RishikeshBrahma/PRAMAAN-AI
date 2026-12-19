import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from typing import TypeVar
from uuid import UUID, uuid4

from pydantic import BaseModel

from app.core.errors import AppError
from app.intelligence import engine, planner
from app.intelligence.schemas import FieldSpec
from app.intelligence.validation import RuleSpec
from app.repositories.base import OrderRecord, TaskRepository
from app.schemas.tasks import Assign, AssignReviewer, CreateOrder, Order, Profile, Session, Template

T = TypeVar('T', bound=BaseModel)


class TaskService:
    def __init__(self, repository: TaskRepository):
        self.repository = repository

    @staticmethod
    def _role(actor: Profile, *roles: str) -> None:
        if actor.role not in roles:
            raise AppError(403, 'forbidden', 'Your role cannot perform this operation.')

    @staticmethod
    def _fingerprint(payload: object) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, separators=(',', ':')).encode()).hexdigest()

    def once(self, actor: Profile, operation: str, key: str, payload: object, action: Callable[[], T]) -> T:
        if not key.strip() or len(key) > 200:
            raise AppError(400, 'invalid_idempotency_key', 'Idempotency-Key must contain 1 to 200 characters.')
        def audited() -> T:
            result = action()
            refs = {'resource_id': str(getattr(result, 'id'))}
            if hasattr(result, 'session_id'):
                refs['session_id'] = str(result.session_id)
            if hasattr(result, 'order_id'):
                refs['order_id'] = str(result.order_id)
            self.repository.append_audit(actor.id, operation, refs)
            return result

        return self.repository.once((str(actor.id), operation, key), self._fingerprint(payload), audited)

    def _order(self, order_id: UUID) -> OrderRecord:
        record = self.repository.order(order_id)
        if record is None:
            raise AppError(404, 'not_found', 'Work order not found.')
        return record

    @staticmethod
    def _visible(actor: Profile, record: OrderRecord) -> bool:
        return (actor.role == 'admin' or (actor.role == 'supervisor' and record.created_by == actor.id)
                or (actor.role == 'worker' and record.order.worker_id == actor.id)
                or (actor.role == 'expert' and record.order.reviewer_id == actor.id))

    def templates(self) -> list[Template]:
        return self.repository.templates()

    def list_orders(self, actor: Profile, mine: bool = False) -> list[Order]:
        self._role(actor, *(['worker', 'expert'] if mine else ['supervisor', 'admin']))
        with self.repository.transaction():
            return [r.order.model_copy(deep=True) for r in self.repository.orders() if self._visible(actor, r)]

    def create_order(self, actor: Profile, body: CreateOrder, key: str) -> Order:
        self._role(actor, 'supervisor', 'admin')

        def create() -> Order:
            if not any(t.id == body.template_id for t in self.repository.templates()):
                raise AppError(404, 'not_found', 'Task template not found.')
            order = Order(id=uuid4(), template_id=body.template_id, site=body.site, status='created', revision=1)
            self.repository.save_order(OrderRecord(order, actor.id, body.priority, body.due_at), actor.id)
            return order

        return self.once(actor, 'createOrder', key, body.model_dump(mode='json'), create)

    def assign(self, actor: Profile, order_id: UUID, body: Assign, key: str) -> Order:
        self._role(actor, 'supervisor', 'admin')

        def assign_worker() -> Order:
            record = self._order(order_id)
            if not self._visible(actor, record):
                raise AppError(404, 'not_found', 'Work order not found.')
            worker = self.repository.profile(body.worker_id)
            if worker is None or worker.role != 'worker':
                raise AppError(404, 'worker_not_found', 'Worker not found.')
            if record.order.status not in {'created', 'assigned'}:
                raise AppError(409, 'invalid_state', 'An active work order cannot be reassigned.')
            order = record.order.model_copy(update={'worker_id': worker.id, 'status': 'assigned', 'revision': record.order.revision + 1})
            self.repository.save_order(replace(record, order=order), actor.id)
            return order

        return self.once(actor, 'assignOrder', key, [str(order_id), str(body.worker_id)], assign_worker)

    def assign_reviewer(self, actor: Profile, order_id: UUID, body: AssignReviewer, key: str) -> Order:
        self._role(actor, 'supervisor', 'admin')

        def assign() -> Order:
            record = self._order(order_id)
            if not self._visible(actor, record):
                raise AppError(404, 'not_found', 'Work order not found.')
            session = self.repository.session_for_order(order_id)
            if session and (session.status in {'submitted', 'reviewed'} or self.repository.reports(session.id)):
                raise AppError(409, 'invalid_state', 'A submitted review cannot be reassigned.')
            reviewer = self.repository.profile(body.reviewer_id)
            if reviewer is None or reviewer.role != 'expert' or reviewer.id in {record.created_by, record.order.worker_id}:
                raise AppError(404, 'reviewer_not_found', 'Expert reviewer not found.')
            order = record.order.model_copy(update={'reviewer_id': reviewer.id, 'revision': record.order.revision + 1})
            self.repository.save_order(replace(record, order=order), actor.id)
            return order

        return self.once(actor, 'assignReviewer', key, [str(order_id), str(body.reviewer_id)], assign)

    def start(self, actor: Profile, order_id: UUID, key: str) -> Session:
        self._role(actor, 'worker')

        def start_session() -> Session:
            record = self._order(order_id)
            if record.order.worker_id != actor.id:
                raise AppError(404, 'not_found', 'Work order not found.')
            existing = self.repository.session_for_order(order_id)
            if existing:
                return existing
            if record.order.status != 'assigned':
                raise AppError(409, 'invalid_state', 'Work order must be assigned before starting.')
            template = next(t for t in self.repository.templates() if t.id == record.order.template_id)
            try:
                fields = [FieldSpec.model_validate(f) for f in template.fields]
                rules = [RuleSpec.model_validate(r) for r in template.rules]
                snapshot = engine.evaluate(fields, rules, [])
                action, snapshot = planner.plan_snapshot(template.actions, fields, snapshot, [])
            except (ValueError, TypeError):
                raise AppError(409, 'invalid_template', 'Task template configuration is invalid.') from None
            session = Session(id=uuid4(), order_id=order_id, status='collecting', revision=1,
                              completed=0, required=sum(bool(f.get('required')) for f in template.fields),
                              next_action=action, issues=[])
            order = record.order.model_copy(update={'status': 'in_progress', 'revision': record.order.revision + 1})
            self.repository.save_order(replace(record, order=order), actor.id)
            self.repository.save_session(session)
            self.repository.save_snapshot(session.id, session.revision, snapshot)
            return session

        return self.once(actor, 'startSession', key, str(order_id), start_session)

    def get_session(self, actor: Profile, session_id: UUID) -> Session:
        with self.repository.transaction():
            session = self.repository.session(session_id)
            if session is None or not self._visible(actor, self._order(session.order_id)):
                raise AppError(404, 'not_found', 'Session not found.')
            return session

    def require_worker_session(self, actor: Profile, session_id: UUID) -> Session:
        self._role(actor, 'worker')
        session = self.get_session(actor, session_id)
        if self._order(session.order_id).order.worker_id != actor.id:
            raise AppError(404, 'not_found', 'Session not found.')
        return session
