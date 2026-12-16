import os
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.engine import make_engine
from app.intelligence.schemas import Confirmation, Context, ObservationInput, Source
from app.models.persistence import ObservationRow, ProfileRow, SnapshotRow, TemplateRow
from app.repositories.postgres import PostgresTaskRepository
from app.schemas.tasks import Assign, CreateOrder
from app.services.evidence import EvidenceService
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService
from app.storage.private import MemoryEvidenceStorage
from app.task_packs.simulated.rectangle import rectangle

pytestmark = pytest.mark.skipif(os.getenv('RUN_POSTGRES_TESTS') != '1', reason='Requires explicit PostgreSQL test opt-in')


def test_intelligence_persistence_and_immutability_rollback():
    engine = make_engine(get_settings())
    try:
        with engine.connect() as connection:
            outer = connection.begin()
            try:
                supervisor_id, worker_id, template_id = uuid4(), uuid4(), uuid4()
                connection.execute(insert(ProfileRow), [{'id': supervisor_id, 'role': 'supervisor'}, {'id': worker_id, 'role': 'worker'}])
                fixture = rectangle()
                connection.execute(insert(TemplateRow).values(id=template_id, version=1, name=fixture.name,
                    simulated=True, approved=False, fields=fixture.fields, rules=fixture.rules, actions=fixture.actions))
                factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
                repo = PostgresTaskRepository(factory, allow_simulated=True)
                tasks = TaskService(repo)
                supervisor, worker = repo.profile(supervisor_id), repo.profile(worker_id)
                order = tasks.create_order(supervisor, CreateOrder(template_id=template_id, site='Synthetic', priority='low'), 'create')
                tasks.assign(supervisor, order.id, Assign(worker_id=worker_id), 'assign')
                session = tasks.start(worker, order.id, 'start')
                evidence = EvidenceService(repo, tasks, MemoryEvidenceStorage(), 1000)
                record = evidence.ingest(worker, session.id, 'text', 'text', b'Synthetic length', text=True)
                service = IntelligenceService(repo, tasks)
                body = ObservationInput(field_key='length', raw_value=2000, unit='cm',
                    context=Context(asset_id='box', measurement_type='length', period='test'),
                    sources=(Source(evidence_id=record.id, modality='text'),))
                obs = service.record(worker, session.id, body, 'record')
                state = service.confirm(worker, session.id, Confirmation(observation_id=obs.id, expected_revision=1, decision='confirm'), 'confirm')
                fresh_repo = PostgresTaskRepository(factory, allow_simulated=True)
                assert fresh_repo.observations(session.id)[-1].normalized_value == 20
                assert fresh_repo.session(session.id).revision == state.revision
                fresh_service = IntelligenceService(fresh_repo, TaskService(fresh_repo))
                assert fresh_service.record(worker, session.id, body, 'record').id == obs.id
                assert connection.scalar(select(SnapshotRow.revision).where(SnapshotRow.session_id == session.id,
                    SnapshotRow.revision == state.revision)) == state.revision
                with pytest.raises(DBAPIError):
                    with connection.begin_nested():
                        connection.execute(text('UPDATE pramaan.observations SET revision=revision WHERE id=:id'), {'id': obs.id})
                assert connection.scalar(select(ObservationRow.id).where(ObservationRow.id == obs.id)) == obs.id
            finally:
                outer.rollback()
    finally:
        engine.dispose()
