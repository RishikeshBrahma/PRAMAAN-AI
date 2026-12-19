import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.ai.providers.health import HealthRegistry, Impact, Scope, Status
from app.ai.providers.health_postgres import PostgresHealthStore
from app.core.config import get_settings
from app.database.engine import make_engine
from app.models.persistence import ProviderHealthEventRow, ProviderHealthRow

pytestmark = pytest.mark.skipif(os.getenv('RUN_POSTGRES_TESTS') != '1', reason='Requires explicit PostgreSQL test opt-in')


def test_registry_reconstructed_from_postgres_and_history_rollback():
    engine = make_engine(get_settings())
    scope = Scope('groq', 'synthetic-test-' + uuid4().hex, 'text')
    now = datetime.now(timezone.utc)
    try:
        with engine.connect() as connection:
            outer = connection.begin()
            try:
                factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
                first = HealthRegistry(PostgresHealthStore(factory), clock=lambda: now)
                lease, _ = first.acquire(scope, lease_seconds=5)
                first.failure(lease, Impact(Status.RATE_LIMITED, 'rate_limited', now + timedelta(seconds=10)))
                # Recreate the store and registry as a new application instance would.
                fresh_factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
                fresh = HealthRegistry(PostgresHealthStore(fresh_factory), clock=lambda: now)
                assert fresh.inspect(scope).status == Status.RATE_LIMITED
                assert fresh.acquire(scope, lease_seconds=5)[0] is None
                later = HealthRegistry(PostgresHealthStore(fresh_factory), clock=lambda: now + timedelta(seconds=10))
                probe, reason = later.acquire(scope, lease_seconds=5)
                assert reason == 'recovery'
                other = HealthRegistry(PostgresHealthStore(fresh_factory), clock=lambda: now + timedelta(seconds=10))
                assert other.acquire(scope, lease_seconds=5)[1] == 'recovery_in_progress'
                later.success(probe)
                assert other.inspect(scope).status == Status.AVAILABLE
                query = select(ProviderHealthEventRow.event).where(ProviderHealthEventRow.model == scope.model)
                assert set(connection.scalars(query)) == {'failure', 'recovery_started', 'recovery_succeeded'}
                assert connection.scalar(select(ProviderHealthRow.status).where(ProviderHealthRow.model == scope.model)) == 'AVAILABLE'
            finally:
                outer.rollback()
    finally:
        engine.dispose()
