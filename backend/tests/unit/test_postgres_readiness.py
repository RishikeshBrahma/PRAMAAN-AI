from contextlib import nullcontext
from unittest.mock import Mock

from app.models.persistence import Base, SCHEMA
from app.repositories.postgres import PostgresTaskRepository


def test_readiness_requires_all_application_tables(monkeypatch):
    repo = PostgresTaskRepository(Mock())
    db = Mock()
    monkeypatch.setattr(repo, '_db', lambda: nullcontext(db))
    tables = {table.name for table in Base.metadata.tables.values() if table.schema == SCHEMA}
    db.scalars.return_value = tables
    assert repo.ready()
    db.scalars.return_value = tables - {'reports', 'expert_reviews'}
    assert not repo.ready()
