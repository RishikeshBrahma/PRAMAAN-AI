import os
from uuid import uuid4

import pymupdf
import pytest
from sqlalchemy import insert
from sqlalchemy.orm import sessionmaker

from app.ai.providers.health import HealthRegistry, MemoryHealthStore
from app.ai.providers.router import ProviderRouter
from app.ai.vision.ocr import TesseractOCR
from app.core.config import get_settings
from app.database.engine import make_engine
from app.models.persistence import ProfileRow, TemplateRow
from app.repositories.postgres import PostgresTaskRepository
from app.schemas.tasks import Assign, AssignReviewer, CreateOrder
from app.services.documents import DocumentOptions, DocumentService
from app.services.evidence import EvidenceService
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService
from app.storage.private import MemoryEvidenceStorage
from app.task_packs.simulated.rectangle import rectangle

pytestmark = pytest.mark.skipif(os.getenv('RUN_POSTGRES_TESTS') != '1', reason='Requires explicit PostgreSQL test opt-in')


def test_document_persistence_and_reviewer_rollback():
    settings = get_settings()
    engine = make_engine(settings)
    try:
        with engine.connect() as connection:
            outer = connection.begin()
            try:
                supervisor_id, worker_id, expert_id, template_id = (uuid4() for _ in range(4))
                connection.execute(insert(ProfileRow), [
                    {'id': supervisor_id, 'role': 'supervisor'}, {'id': worker_id, 'role': 'worker'},
                    {'id': expert_id, 'role': 'expert'}])
                fixture = rectangle()
                connection.execute(insert(TemplateRow).values(id=template_id, version=1, name=fixture.name,
                    simulated=True, approved=False, fields=fixture.fields, rules=fixture.rules, actions=fixture.actions))
                factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
                repo = PostgresTaskRepository(factory, allow_simulated=True)
                tasks = TaskService(repo)
                supervisor, worker, expert = (repo.profile(i) for i in (supervisor_id, worker_id, expert_id))
                order = tasks.create_order(supervisor, CreateOrder(template_id=template_id, site='Synthetic', priority='low'), 'create')
                tasks.assign(supervisor, order.id, Assign(worker_id=worker_id), 'assign')
                tasks.assign_reviewer(supervisor, order.id, AssignReviewer(reviewer_id=expert_id), 'reviewer')
                session = tasks.start(worker, order.id, 'start')
                storage = MemoryEvidenceStorage()
                with pymupdf.open() as pdf:
                    pdf.new_page().insert_text((40, 60), 'length: 13 m')
                    data = pdf.tobytes()
                evidence = EvidenceService(repo, tasks, storage, settings.max_upload_bytes).ingest(
                    worker, session.id, 'pdf', 'document', data, declared_mime='application/pdf')

                def service(repository):
                    task_service = TaskService(repository)
                    return DocumentService(repository, task_service, IntelligenceService(repository, task_service),
                        storage, ProviderRouter(settings, HealthRegistry(MemoryHealthStore())), TesseractOCR(settings), settings)

                options = DocumentOptions(field_keys=['length'], record_candidates=True)
                result = service(repo).analyze(worker, session.id, evidence.id, options)
                fresh = PostgresTaskRepository(factory, allow_simulated=True)
                restored = service(fresh)
                assert restored.analyze(worker, session.id, evidence.id, options) == result
                assert restored.status(expert, session.id, evidence.id)['processing_status'] == 'completed'
                assert restored.original(expert, session.id, evidence.id) == data
                assert fresh.observations(session.id)[0].provenance.page_number == 1
                assert fresh.session(session.id).revision > session.revision
            finally:
                outer.rollback()
    finally:
        engine.dispose()
