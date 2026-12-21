"""Shared FreeModel allowance accounting using the existing append-only event table."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, and_, cast, func, select, text
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.ai.providers.failures import AdapterFailure
from app.models.persistence import ProviderHealthEventRow as EventRow

CYCLE = timedelta(days=30)
LEASE = timedelta(seconds=180)  # longer than the maximum 120-second request timeout
LIMIT = 1_000_000
# Bound the entire request to the documented context and output limits before dispatch.
RESERVATION = 131_072 + 2_048 + 1_024
MAX_CHARGE = 2_500_000_000
RESERVED = 'fm_budget_reserved'
SETTLED = 'fm_budget_settled'
MODEL_MULTIPLIERS = {'deepseek-v4.1-flash-1017': 1, 'glm-5.3-flash': 1}


@dataclass(frozen=True)
class BudgetLease:
    id: UUID
    model: str

    def __post_init__(self):
        if self.model not in MODEL_MULTIPLIERS:
            raise ValueError('Unsupported FreeModel model')

    @property
    def key(self) -> str:
        return self.model + ':' + self.id.hex


@dataclass(frozen=True)
class Entry:
    id: UUID
    at: datetime
    amount: int
    settled: bool = False


class Budget:
    def __init__(self, anchor: datetime, initial_used: int):
        if anchor.tzinfo is None or not 0 <= initial_used <= LIMIT:
            raise ValueError('Verified FreeModel cycle configuration required')
        self.anchor = anchor.astimezone(timezone.utc)
        self.initial_used = initial_used

    def cycle(self, now: datetime) -> tuple[datetime, datetime]:
        if now < self.anchor:
            raise AdapterFailure(kind='invalid_input')
        start = self.anchor + ((now - self.anchor) // CYCLE) * CYCLE
        return start, start + CYCLE

    def check(self, now: datetime, used: int, recent: int, active: int) -> None:
        start, end = self.cycle(now)
        if used + (self.initial_used if start == self.anchor else 0) + RESERVATION > LIMIT:
            raise AdapterFailure(status=402, code='tokens_exhausted', quota_reset_at=end)
        if recent >= 30 or active >= 3:
            raise AdapterFailure(status=429, code='rate_limit_exceeded', retry_after='60')

    def reserve(self, model: str) -> BudgetLease:
        raise NotImplementedError

    def settle(self, lease: BudgetLease, amount: int) -> None:
        raise NotImplementedError


class MemoryBudget(Budget):
    """Test-only implementation, with the same atomic limits as PostgreSQL."""
    def __init__(self, anchor, initial_used, clock=lambda: datetime.now(timezone.utc)):
        super().__init__(anchor, initial_used)
        self.clock, self.lock = clock, RLock()
        self.entries: dict[UUID, Entry] = {}

    def reserve(self, model: str) -> BudgetLease:
        with self.lock:
            now = self.clock()
            start, _ = self.cycle(now)
            used = sum(e.amount for e in self.entries.values() if e.at >= start)
            recent = sum(e.at > now - timedelta(seconds=60) for e in self.entries.values())
            active = sum(not e.settled and e.at > now - LEASE for e in self.entries.values())
            self.check(now, used, recent, active)
            lease = BudgetLease(uuid4(), model)
            self.entries[lease.id] = Entry(lease.id, now, RESERVATION)
            return lease

    def settle(self, lease: BudgetLease, amount: int) -> None:
        if not 0 <= amount <= MAX_CHARGE:
            raise ValueError('Invalid allowance settlement')
        with self.lock:
            old = self.entries[lease.id]
            if not old.settled:
                self.entries[lease.id] = Entry(lease.id, old.at, amount, True)


class PostgresBudget(Budget):
    """Serialize reservations across processes. No database schema changes."""
    def __init__(self, factory: sessionmaker[Session], anchor: datetime, initial_used: int):
        super().__init__(anchor, initial_used)
        self.factory = factory

    @staticmethod
    def _lock(db):
        db.execute(text('SET TRANSACTION ISOLATION LEVEL READ COMMITTED'))
        db.execute(text("SET LOCAL lock_timeout = '2s'"))
        db.execute(text("SET LOCAL statement_timeout = '5s'"))
        db.execute(text('SELECT pg_advisory_xact_lock(734928106)'))
        return db.scalar(select(func.clock_timestamp()))

    @staticmethod
    def _event(db, lease, now, event, amount):
        db.add(EventRow(id=uuid4(), provider='freemodel', model=lease.key, capability='all',
                        previous_status='AVAILABLE', status='AVAILABLE', event=event,
                        reason=str(amount), created_at=now))

    def reserve(self, model: str) -> BudgetLease:
        with self.factory.begin() as db:
            now = self._lock(db)
            start, _ = self.cycle(now)
            r, s = aliased(EventRow), aliased(EventRow)
            join = and_(s.provider == 'freemodel', s.model == r.model, s.event == SETTLED)
            base = (select(func.coalesce(func.sum(cast(func.coalesce(s.reason, r.reason), BigInteger)), 0))
                    .select_from(r).outerjoin(s, join)
                    .where(r.provider == 'freemodel', r.event == RESERVED, r.created_at >= start))
            used = db.scalar(base)
            recent = db.scalar(select(func.count()).select_from(EventRow).where(
                EventRow.provider == 'freemodel', EventRow.event == RESERVED,
                EventRow.created_at > now - timedelta(seconds=60)))
            active = db.scalar(select(func.count()).select_from(r).outerjoin(s, join).where(
                r.provider == 'freemodel', r.event == RESERVED,
                r.created_at > now - LEASE, s.id.is_(None)))
            self.check(now, int(used), int(recent), int(active))
            lease = BudgetLease(uuid4(), model)
            self._event(db, lease, now, RESERVED, RESERVATION)
            return lease

    def settle(self, lease: BudgetLease, amount: int) -> None:
        if not 0 <= amount <= MAX_CHARGE:
            raise ValueError('Invalid allowance settlement')
        with self.factory.begin() as db:
            now = self._lock(db)
            rows = set(db.scalars(select(EventRow.event).where(EventRow.provider == 'freemodel',
                EventRow.model == lease.key, EventRow.event.in_((RESERVED, SETTLED)))))
            if RESERVED not in rows:
                raise ValueError('Unknown allowance reservation')
            if SETTLED not in rows:
                self._event(db, lease, now, SETTLED, amount)
