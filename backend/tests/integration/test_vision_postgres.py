import os
from uuid import uuid4

import cv2
import numpy as np
import pytest
from sqlalchemy import insert
from sqlalchemy.orm import sessionmaker

from app.ai.vision.ocr import OCRSpan
from app.ai.providers.health import HealthRegistry, MemoryHealthStore
from app.ai.providers.router import ProviderRouter
from app.core.config import get_settings
from app.database.engine import make_engine
from app.models.persistence import ProfileRow, TemplateRow
from app.repositories.postgres import PostgresTaskRepository
from app.services.evidence import EvidenceService
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService
from app.services.vision import ImageOptions, ImageService
from app.schemas.tasks import Assign, CreateOrder
from app.storage.private import MemoryEvidenceStorage
from app.task_packs.simulated.rectangle import rectangle

pytestmark = pytest.mark.skipif(os.getenv('RUN_POSTGRES_TESTS') != '1', reason='Requires explicit PostgreSQL test opt-in')


class SyntheticOCR:
    model = 'synthetic-ocr'
    def __init__(self):
        self.calls = 0
    def extract(self, data, dimensions):
        self.calls += 1
        return [OCRSpan(text='length: 13 m')]


def test_image_analysis_persists_and_replays_rollback():
    settings = get_settings().model_copy(update={'enable_local_ocr': True})
    engine = make_engine(settings)
    try:
        with engine.connect() as connection:
            outer = connection.begin()
            try:
                supervisor_id, worker_id, template_id = uuid4(), uuid4(), uuid4()
                connection.execute(insert(ProfileRow), [{'id': supervisor_id, 'role': 'supervisor'},
                                                        {'id': worker_id, 'role': 'worker'}])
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
                storage = MemoryEvidenceStorage()
                image = np.full((100, 400), 245, dtype=np.uint8)
                cv2.putText(image, 'length: 13 m', (10, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 10, 3)
                data = cv2.imencode('.png', image)[1].tobytes()
                evidence = EvidenceService(repo, tasks, storage, 100000).ingest(worker, session.id, 'image', 'image', data)
                ocr = SyntheticOCR()
                def service(repository):
                    task_service = TaskService(repository)
                    return ImageService(repository, task_service, IntelligenceService(repository, task_service),
                        storage, ProviderRouter(settings, HealthRegistry(MemoryHealthStore())), ocr, settings)
                options = ImageOptions(field_keys=['length'], record_candidates=True)
                result = service(repo).analyze(worker, session.id, evidence.id, options)
                fresh = PostgresTaskRepository(factory, allow_simulated=True)
                assert service(fresh).analyze(worker, session.id, evidence.id, options) == result
                assert ocr.calls == 1
                assert fresh.observations(session.id)[0].provenance.evidence_id == evidence.id
                assert fresh.session(session.id).revision > session.revision
            finally:
                outer.rollback()
    finally:
        engine.dispose()
