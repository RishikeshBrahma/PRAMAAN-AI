from collections.abc import Callable
from contextlib import AbstractContextManager
from threading import RLock
from typing import TypeVar, cast
from uuid import UUID

from pydantic import BaseModel

from app.core.errors import AppError
from app.repositories.base import OrderRecord
from app.schemas.tasks import Profile, Session, Template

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
        )]
        self._orders: dict[UUID, OrderRecord] = {}
        self._sessions: dict[UUID, Session] = {}
        self._requests: dict[tuple[str, str, str], tuple[str, BaseModel]] = {}

    def transaction(self) -> AbstractContextManager:
        return self._lock

    def profile(self, user_id: UUID) -> Profile | None:
        value = self._profiles.get(user_id)
        return value.model_copy(deep=True) if value else None

    def templates(self) -> list[Template]:
        return [value.model_copy(deep=True) for value in self._templates]

    def orders(self) -> list[OrderRecord]:
        return list(self._orders.values())

    def order(self, order_id: UUID) -> OrderRecord | None:
        return self._orders.get(order_id)

    def save_order(self, record: OrderRecord) -> None:
        self._orders[record.order.id] = record

    def session(self, session_id: UUID) -> Session | None:
        value = self._sessions.get(session_id)
        return value.model_copy(deep=True) if value else None

    def session_for_order(self, order_id: UUID) -> Session | None:
        return next((s.model_copy(deep=True) for s in self._sessions.values() if s.order_id == order_id), None)

    def save_session(self, session: Session) -> None:
        self._sessions[session.id] = session.model_copy(deep=True)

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
