"""Deterministic provider health state and demand-driven recovery."""
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from enum import StrEnum
import logging
import re
from threading import RLock
from typing import Callable, Generator, Literal, Protocol
from uuid import UUID, uuid4

logger = logging.getLogger('pramaan.provider_health')
Provider = Literal['groq', 'gemini', 'openai', 'sarvam', 'freemodel']
Capability = Literal['text', 'vision', 'stt', 'tts']


class Status(StrEnum):
    AVAILABLE = 'AVAILABLE'
    RATE_LIMITED = 'RATE_LIMITED'
    QUOTA_EXHAUSTED = 'QUOTA_EXHAUSTED'
    DEGRADED = 'DEGRADED'
    AUTH_FAILED = 'AUTH_FAILED'
    DISABLED = 'DISABLED'


@dataclass(frozen=True)
class Scope:
    provider: Provider
    model: str
    capability: Capability | Literal['all']

    def __post_init__(self):
        if self.provider not in {'groq', 'gemini', 'openai', 'sarvam', 'freemodel'} or self.capability not in {'text', 'vision', 'stt', 'tts', 'all'}:
            raise ValueError('Invalid provider scope')
        if (self.capability == 'all') != (self.model == 'all-models'):
            raise ValueError('Invalid provider-wide scope')
        parts = self.model.split('/')
        sarvam_model = self.provider == 'sarvam' and self.model in {'saaras:v4', 'bulbul:v3'}
        if not sarvam_model and (len(self.model) > 80 or len(parts) > (2 if self.provider == 'groq' else 1)
                or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', part)
                       or part.lower().startswith(('sk-', 'gsk_', 'aiza', 'aq.', 'bearer')) for part in parts)):
            raise ValueError('Invalid model identifier')

    @classmethod
    def provider_wide(cls, provider: Provider) -> 'Scope':
        return cls(provider, 'all-models', 'all')

    def log_id(self) -> str:
        # Model names can be misconfigured with credentials. Keep them out of logs.
        import hashlib
        digest = hashlib.sha256(self.model.encode()).hexdigest()[:12]
        return f'{self.provider}:{self.capability}:{digest}'


@dataclass
class Health:
    status: Status
    updated_at: datetime
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    consecutive_failures: int = 0
    failure_reason: str | None = None
    cooldown_until: datetime | None = None
    generation: int = 0
    probe_token: UUID | None = None
    probe_until: datetime | None = None


@dataclass(frozen=True)
class Event:
    previous: Status
    status: Status
    event: str
    reason: str | None
    at: datetime


@dataclass(frozen=True)
class Lease:
    scope: Scope
    generation: int
    probe_token: UUID | None = None


@dataclass(frozen=True)
class Impact:
    status: Status
    reason: str
    retry_at: datetime | None = None
    quota_reset_at: datetime | None = None

    def __post_init__(self):
        if self.reason not in {'rate_limited', 'quota_exhausted', 'auth_failed', 'timeout', 'connection', 'server_error', 'unsupported_model', 'billing_restricted'}:
            raise ValueError('Invalid health reason')
        if any(value is not None and value.tzinfo is None for value in (self.retry_at, self.quota_reset_at)):
            raise ValueError('Health timestamps must be timezone-aware')


class HealthStore(Protocol):
    def locked(self, scope: Scope, now: datetime): ...
    def peek(self, scope: Scope) -> Health | None: ...


class MemoryHealthStore:
    def __init__(self):
        self.states: dict[Scope, Health] = {}
        self.events: list[tuple[Scope, Event]] = []
        self.lock = RLock()

    @contextmanager
    def locked(self, scope: Scope, now: datetime) -> Generator[tuple[Health, list[Event]], None, None]:
        with self.lock:
            state = replace(self.states.get(scope, Health(Status.AVAILABLE, now)))
            events: list[Event] = []
            yield state, events
            self.states[scope] = state
            self.events.extend((scope, event) for event in events)

    def peek(self, scope: Scope) -> Health | None:
        with self.lock:
            state = self.states.get(scope)
            return replace(state) if state else None


class HealthRegistry:
    def __init__(self, store: HealthStore, *, clock: Callable[[], datetime] | None = None,
                 rate_seconds: int = 60, degraded_seconds: int = 60, grace_seconds: int = 5):
        self.store = store
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.rate_seconds = rate_seconds
        self.degraded_seconds = degraded_seconds
        self.grace_seconds = grace_seconds

    @contextmanager
    def _locked(self, scope: Scope):
        now = self.clock()
        events: list[Event] = []
        with self.store.locked(scope, now) as (state, events):
            yield state, events, now
        for event in events:
            logger.info('scope=%s event=%s previous=%s status=%s reason=%s',
                        scope.log_id(), event.event, event.previous, event.status, event.reason)

    def acquire(self, scope: Scope, *, lease_seconds: float) -> tuple[Lease | None, str]:
        if lease_seconds <= 0:
            return None, 'deadline'
        with self._locked(scope) as (state, events, now):
            if state.status == Status.AVAILABLE:
                return Lease(scope, state.generation), 'available'
            if state.status in {Status.DISABLED, Status.AUTH_FAILED}:
                return None, state.status.lower()
            if state.status == Status.QUOTA_EXHAUSTED and state.cooldown_until is None:
                return None, 'quota_reset_unknown'
            if state.cooldown_until is None or now < state.cooldown_until:
                return None, 'cooldown'
            if state.probe_token and state.probe_until and now < state.probe_until:
                return None, 'recovery_in_progress'
            state.generation += 1
            state.probe_token = uuid4()
            state.probe_until = now + timedelta(seconds=lease_seconds + self.grace_seconds)
            state.updated_at = now
            events.append(Event(state.status, state.status, 'recovery_started', state.failure_reason, now))
            return Lease(scope, state.generation, state.probe_token), 'recovery'

    @staticmethod
    def _matches(state: Health, lease: Lease) -> bool:
        return state.generation == lease.generation and state.probe_token == lease.probe_token

    def success(self, lease: Lease) -> None:
        with self._locked(lease.scope) as (state, events, now):
            if not self._matches(state, lease):
                return
            previous = state.status
            state.status = Status.AVAILABLE
            state.last_success_at = now
            state.consecutive_failures = 0
            state.failure_reason = None
            state.cooldown_until = state.probe_token = state.probe_until = None
            state.updated_at = now
            if lease.probe_token:
                state.generation += 1
                events.append(Event(previous, state.status, 'recovery_succeeded', None, now))

    def failure(self, lease: Lease, impact: Impact) -> None:
        if impact.status not in {Status.RATE_LIMITED, Status.QUOTA_EXHAUSTED, Status.DEGRADED, Status.AUTH_FAILED, Status.DISABLED}:
            raise ValueError('Invalid health impact')
        with self._locked(lease.scope) as (state, events, now):
            if not self._matches(state, lease):
                return
            previous = state.status
            state.status = impact.status
            state.last_failure_at = now
            state.consecutive_failures += 1
            state.failure_reason = impact.reason
            if impact.status == Status.QUOTA_EXHAUSTED:
                resets = [d for d in (impact.quota_reset_at, impact.retry_at) if d is not None]
                state.cooldown_until = max(resets) if impact.quota_reset_at is not None else None
            elif impact.status in {Status.RATE_LIMITED, Status.DEGRADED}:
                seconds = self.rate_seconds if impact.status == Status.RATE_LIMITED else self.degraded_seconds
                state.cooldown_until = max(now, impact.retry_at or now + timedelta(seconds=seconds))
            else:
                state.cooldown_until = None
            state.probe_token = state.probe_until = None
            state.generation += 1
            state.updated_at = now
            events.append(Event(previous, state.status, 'recovery_failed' if lease.probe_token else 'failure',
                                impact.reason, now))

    def neutral(self, lease: Lease) -> None:
        if not lease.probe_token:
            return
        with self._locked(lease.scope) as (state, events, now):
            if self._matches(state, lease):
                # Keep the reservation until expiry to prevent repeated inconclusive probes.
                state.generation += 1
                state.updated_at = now
                events.append(Event(state.status, state.status, 'recovery_inconclusive', None, now))

    def admin(self, scope: Scope, *, disabled: bool) -> None:
        """Operator-only operation, exposed through a local DB-authorized CLI."""
        with self._locked(scope) as (state, events, now):
            previous = state.status
            state.status = Status.DISABLED if disabled else Status.AVAILABLE
            state.failure_reason = 'admin_disabled' if disabled else None
            state.consecutive_failures = 0
            state.cooldown_until = state.probe_token = state.probe_until = None
            state.generation += 1
            state.updated_at = now
            events.append(Event(previous, state.status, 'admin_disable' if disabled else 'admin_reset',
                                state.failure_reason, now))

    def inspect(self, scope: Scope) -> Health:
        with self._locked(scope) as (state, _, _):
            return replace(state)

    def peek(self, scope: Scope) -> Health | None:
        """Read-only diagnostics. Unseen scopes are not initialized."""
        return self.store.peek(scope)
