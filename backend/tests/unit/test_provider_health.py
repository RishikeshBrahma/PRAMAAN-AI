from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from app.ai.providers.failures import AdapterFailure, classify, retry_time
from app.ai.providers.health import HealthRegistry, Impact, MemoryHealthStore, Scope, Status

NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)
SCOPE = Scope('groq', 'synthetic-model', 'text')


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def test_rate_limit_recovery_and_stale_success():
    clock = Clock()
    registry = HealthRegistry(MemoryHealthStore(), clock=clock, rate_seconds=10)
    first, _ = registry.acquire(SCOPE, lease_seconds=5)
    old, _ = registry.acquire(SCOPE, lease_seconds=5)
    registry.failure(first, Impact(Status.RATE_LIMITED, 'rate_limited', NOW + timedelta(seconds=20)))
    registry.success(old)
    assert registry.inspect(SCOPE).status == Status.RATE_LIMITED
    assert registry.acquire(SCOPE, lease_seconds=5)[0] is None
    clock.advance(20)
    probe, reason = registry.acquire(SCOPE, lease_seconds=5)
    assert reason == 'recovery' and probe.probe_token
    registry.success(probe)
    state = registry.inspect(SCOPE)
    assert state.status == Status.AVAILABLE and state.consecutive_failures == 0
    assert state.last_success_at == clock.now


def test_quota_needs_known_reset_or_admin_and_auth_needs_admin():
    clock = Clock()
    registry = HealthRegistry(MemoryHealthStore(), clock=clock)
    lease, _ = registry.acquire(SCOPE, lease_seconds=5)
    registry.failure(lease, Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted', retry_at=NOW + timedelta(seconds=5)))
    clock.advance(100000)
    assert registry.acquire(SCOPE, lease_seconds=5)[1] == 'quota_reset_unknown'
    registry.admin(SCOPE, disabled=False)
    lease, _ = registry.acquire(SCOPE, lease_seconds=5)
    registry.failure(lease, Impact(Status.QUOTA_EXHAUSTED, 'quota_exhausted',
        retry_at=clock.now + timedelta(seconds=20), quota_reset_at=clock.now + timedelta(seconds=10)))
    clock.advance(10)
    assert registry.acquire(SCOPE, lease_seconds=5)[0] is None
    clock.advance(10)
    probe, _ = registry.acquire(SCOPE, lease_seconds=5)
    registry.failure(probe, Impact(Status.AUTH_FAILED, 'auth_failed'))
    clock.advance(100000)
    assert registry.acquire(SCOPE, lease_seconds=5)[1] == 'auth_failed'
    registry.admin(SCOPE, disabled=True)
    assert registry.acquire(SCOPE, lease_seconds=5)[1] == 'disabled'
    registry.admin(SCOPE, disabled=False)
    assert registry.acquire(SCOPE, lease_seconds=5)[0]


def test_concurrent_recovery_and_expired_lease_fencing():
    clock = Clock()
    store = MemoryHealthStore()
    registry = HealthRegistry(store, clock=clock, rate_seconds=1, grace_seconds=1)
    lease, _ = registry.acquire(SCOPE, lease_seconds=2)
    registry.failure(lease, Impact(Status.RATE_LIMITED, 'rate_limited'))
    clock.advance(1)
    barrier = Barrier(16)

    def acquire(_):
        barrier.wait()
        return HealthRegistry(store, clock=clock, grace_seconds=1).acquire(SCOPE, lease_seconds=2)[0]

    with ThreadPoolExecutor(max_workers=16) as pool:
        leases = [x for x in pool.map(acquire, range(16)) if x]
    assert len(leases) == 1
    clock.advance(4)
    replacement, _ = registry.acquire(SCOPE, lease_seconds=2)
    registry.success(leases[0])
    assert registry.inspect(SCOPE).status == Status.RATE_LIMITED
    registry.success(replacement)
    assert registry.inspect(SCOPE).status == Status.AVAILABLE


def test_inconclusive_probe_does_not_allow_immediate_repeat():
    clock = Clock()
    registry = HealthRegistry(MemoryHealthStore(), clock=clock, rate_seconds=1, grace_seconds=1)
    lease, _ = registry.acquire(SCOPE, lease_seconds=2)
    registry.failure(lease, Impact(Status.RATE_LIMITED, 'rate_limited'))
    clock.advance(1)
    probe, _ = registry.acquire(SCOPE, lease_seconds=2)
    registry.neutral(probe)
    assert registry.acquire(SCOPE, lease_seconds=2)[1] == 'recovery_in_progress'
    clock.advance(3)
    assert registry.acquire(SCOPE, lease_seconds=2)[0]


@pytest.mark.parametrize('provider,status,code,category,impact', [
    ('openai', 429, 'insufficient_quota', 'quota_exhausted', Status.QUOTA_EXHAUSTED),
    ('openai', 429, 'credit_balance_exhausted', 'quota_exhausted', Status.QUOTA_EXHAUSTED),
    ('openai', 429, 'project_spend_limit_exceeded', 'quota_exhausted', Status.QUOTA_EXHAUSTED),
    ('gemini', 429, 'RESOURCE_EXHAUSTED', 'rate_limited', Status.RATE_LIMITED),
    ('groq', 429, None, 'rate_limited', Status.RATE_LIMITED),
    ('sarvam', 401, None, 'auth_failed', Status.AUTH_FAILED),
    ('groq', 400, 'invalid_api_key', 'auth_failed', Status.AUTH_FAILED),
    ('openai', 400, 'invalid_request_error', 'invalid_input', None),
    ('gemini', 403, 'safety', 'refusal', None),
    ('groq', 503, None, 'degraded', Status.DEGRADED),
])
def test_structured_failure_classification(provider, status, code, category, impact):
    failure = AdapterFailure.from_http(status, code, {'Retry-After': '30'})
    result, effect = classify(provider, failure, NOW)
    assert result == category
    assert (effect.status if effect else None) == impact
    if impact == Status.RATE_LIMITED:
        assert effect.retry_at == NOW + timedelta(seconds=30)


def test_retry_after_date_and_invalid_metadata():
    assert retry_time('Fri, 18 Dec 2026 00:01:00 GMT', NOW) == NOW + timedelta(minutes=1)
    assert retry_time('invalid', NOW) is None
    assert retry_time('999999999999', NOW).year == 9999
