"""PostgreSQL-backed atomic health state and append-only transition history."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from typing import Generator
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.ai.providers.health import Event, Health, Scope, Status
from app.models.persistence import ProviderHealthEventRow, ProviderHealthRow


class PostgresHealthStore:
    def __init__(self, factory: sessionmaker[Session]):
        self.factory = factory

    def peek(self, scope: Scope) -> Health | None:
        with self.factory() as db:
            row = db.scalar(select(ProviderHealthRow).filter_by(**asdict(scope)))
            if row is None:
                return None
            return Health(status=Status(row.status), updated_at=row.updated_at, last_success_at=row.last_success_at,
                last_failure_at=row.last_failure_at, consecutive_failures=row.consecutive_failures,
                failure_reason=row.failure_reason, cooldown_until=row.cooldown_until, generation=row.generation,
                probe_token=row.probe_token, probe_until=row.probe_until)

    @contextmanager
    def locked(self, scope: Scope, now: datetime) -> Generator[tuple[Health, list[Event]], None, None]:
        key = asdict(scope)
        with self.factory.begin() as db:
            db.execute(text("SET LOCAL lock_timeout = '2s'"))
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            db.execute(insert(ProviderHealthRow).values(**key, status=Status.AVAILABLE.value, updated_at=now,
                       consecutive_failures=0, generation=0).on_conflict_do_nothing())
            row = db.scalar(select(ProviderHealthRow).filter_by(**key).with_for_update())
            if row is None:
                raise RuntimeError('Provider health row unavailable')
            state = Health(status=Status(row.status), updated_at=row.updated_at, last_success_at=row.last_success_at,
                last_failure_at=row.last_failure_at, consecutive_failures=row.consecutive_failures,
                failure_reason=row.failure_reason, cooldown_until=row.cooldown_until, generation=row.generation,
                probe_token=row.probe_token, probe_until=row.probe_until)
            events: list[Event] = []
            yield state, events
            values = asdict(state)
            values['status'] = state.status.value
            for name, value in values.items():
                setattr(row, name, value)
            for event in events:
                db.add(ProviderHealthEventRow(id=uuid4(), **key, previous_status=event.previous.value,
                    status=event.status.value, event=event.event, reason=event.reason, created_at=event.at))
