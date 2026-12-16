import os
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, func
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.engine import make_engine
from app.models.persistence import AuditRow, ProfileRow, TemplateRow
from app.repositories.postgres import PostgresTaskRepository
from app.schemas.tasks import Assign, CreateOrder
from app.services.evidence import EvidenceService
from app.services.tasks import TaskService
from app.storage.private import MemoryEvidenceStorage

pytestmark = pytest.mark.skipif(os.getenv('RUN_POSTGRES_TESTS') != '1', reason='Requires explicit PostgreSQL test opt-in')


def test_postgres_lifecycle_idempotency_and_audit_rollback():
    engine = make_engine(get_settings())
    try:
        with engine.connect() as connection:
            outer = connection.begin()
            try:
                supervisor_id, worker_id, template_id = uuid4(), uuid4(), uuid4()
                connection.execute(insert(ProfileRow), [{'id': supervisor_id, 'role': 'supervisor'}, {'id': worker_id, 'role': 'worker'}])
                connection.execute(insert(TemplateRow).values(id=template_id, version=1, name='Synthetic rollback test',
                    simulated=True, approved=True, fields=[{'key': 'sample', 'required': True}], rules=[],
                    actions=[{'type': 'ask', 'instruction': 'Synthetic', 'reason': 'Test'}]))
                factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
                repo = PostgresTaskRepository(factory, allow_simulated=True)
                supervisor, worker = repo.profile(supervisor_id), repo.profile(worker_id)
                service = TaskService(repo)
                body = CreateOrder(template_id=template_id, site='Synthetic rollback test', priority='low')
                order = service.create_order(supervisor, body, 'create')
                service.assign(supervisor, order.id, Assign(worker_id=worker_id), 'assign')
                session = service.start(worker, order.id, 'start')
                fresh = TaskService(PostgresTaskRepository(factory, allow_simulated=True))
                assert fresh.create_order(supervisor, body, 'create').id == order.id
                assert fresh.get_session(worker, session.id).id == session.id
                storage = MemoryEvidenceStorage()
                evidence = EvidenceService(repo, service, storage, 1000).ingest(worker, session.id, 'note', 'text', b'Synthetic', text=True)
                fresh_evidence = EvidenceService(fresh.repository, fresh, storage, 1000)
                assert fresh_evidence.get(supervisor, session.id, evidence.id).id == evidence.id
                assert fresh_evidence.ingest(worker, session.id, 'note', 'text', b'Synthetic', text=True).id == evidence.id
                assert connection.scalar(select(func.count()).select_from(AuditRow).where(AuditRow.actor_id.in_([supervisor_id, worker_id]))) == 4
                with pytest.raises(Exception) as error:
                    fresh.create_order(supervisor, body.model_copy(update={'site': 'Changed'}), 'create')
                assert getattr(error.value, 'status', None) == 409
            finally:
                outer.rollback()
    finally:
        engine.dispose()
