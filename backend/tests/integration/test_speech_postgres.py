import io
import os
import struct
import wave
from uuid import uuid4

import pytest
from sqlalchemy import insert
from sqlalchemy.orm import sessionmaker

from app.ai.providers.health import HealthRegistry, MemoryHealthStore, Scope
from app.ai.providers.router import AdapterResult, ProviderRouter, Registration
from app.core.config import get_settings
from app.database.engine import make_engine
from app.models.persistence import ProfileRow, TemplateRow
from app.repositories.postgres import PostgresTaskRepository
from app.schemas.tasks import Assign, CreateOrder
from app.services.evidence import EvidenceService
from app.services.intelligence import IntelligenceService
from app.services.speech import SpeechOptions, SpeechService
from app.services.tasks import TaskService
from app.storage.private import MemoryEvidenceStorage
from app.task_packs.simulated.rectangle import rectangle

pytestmark = pytest.mark.skipif(os.getenv('RUN_POSTGRES_TESTS') != '1', reason='Requires explicit PostgreSQL test opt-in')


class FakeSTT:
    is_mock = True

    def __init__(self):
        self.calls = 0

    async def execute(self, request, schema):
        self.calls += 1
        return AdapterResult({'transcript': 'Synthetic length is 12 m.', 'language_code': 'en-IN'})


def test_transcript_provenance_and_replay_rollback():
    settings = get_settings()
    engine = make_engine(settings)
    fake = FakeSTT()
    router = ProviderRouter(settings, HealthRegistry(MemoryHealthStore()), (
        Registration(Scope('sarvam', 'saaras:v4', 'stt'), fake, billing='free'),))
    storage = MemoryEvidenceStorage()
    audio = io.BytesIO()
    with wave.open(audio, 'wb') as wav:
        wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        wav.writeframes(struct.pack('<h', 5000) * 1600)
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
                original = EvidenceService(repo, tasks, storage, 100000).ingest(worker, session.id, 'audio', 'audio', audio.getvalue())
                speech = SpeechService(repo, tasks, IntelligenceService(repo, tasks), storage, router)
                transcript = speech.transcribe(worker, session.id, original.id, SpeechOptions(consent=True), 'transcribe')
                fresh_repo = PostgresTaskRepository(factory, allow_simulated=True)
                fresh_tasks = TaskService(fresh_repo)
                fresh = SpeechService(fresh_repo, fresh_tasks, IntelligenceService(fresh_repo, fresh_tasks), storage, router)
                assert fresh.transcript(worker, session.id, transcript.id).audio_evidence_id == original.id
                assert fresh.transcribe(worker, session.id, original.id, SpeechOptions(consent=True), 'transcribe') == transcript
                assert fake.calls == 1
            finally:
                outer.rollback()
    finally:
        engine.dispose()
