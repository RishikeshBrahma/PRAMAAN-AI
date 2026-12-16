from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import AppError
from app.repositories.mock import InMemoryTaskRepository, MOCK_TEMPLATE_ID, MOCK_USERS
from app.schemas.tasks import Assign, CreateOrder
from app.services.tasks import TaskService


def test_settings_reject_unsafe_modes():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env='production')
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_allowed_origins=['*'])
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mock_jwt_secret='short')


def test_order_lifecycle_and_idempotency():
    repo = InMemoryTaskRepository()
    service = TaskService(repo)
    supervisor = repo.profile(MOCK_USERS['supervisor'])
    worker = repo.profile(MOCK_USERS['worker'])
    body = CreateOrder(template_id=MOCK_TEMPLATE_ID, site='Synthetic site', priority='low')
    order = service.create_order(supervisor, body, 'create-1')
    assert service.create_order(supervisor, body, 'create-1').id == order.id
    with pytest.raises(AppError, match='different request'):
        service.create_order(supervisor, body.model_copy(update={'site': 'Different'}), 'create-1')
    assigned = service.assign(supervisor, order.id, Assign(worker_id=worker.id), 'assign-1')
    assert assigned.status == 'assigned' and assigned.revision == 2
    session = service.start(worker, order.id, 'start-1')
    assert session.required == 1 and session.completed == 0
    assert session.next_action.field_key == 'sample_note'
    assert service.start(worker, order.id, 'start-2').id == session.id
    with pytest.raises(AppError) as error:
        service.assign(supervisor, order.id, Assign(worker_id=MOCK_USERS['other-worker']), 'assign-2')
    assert error.value.status == 409


def test_scope_and_unknown_resources():
    repo = InMemoryTaskRepository()
    service = TaskService(repo)
    supervisor = repo.profile(MOCK_USERS['supervisor'])
    other = repo.profile(MOCK_USERS['other-supervisor'])
    worker = repo.profile(MOCK_USERS['worker'])
    with pytest.raises(AppError) as error:
        service.create_order(worker, CreateOrder(template_id=MOCK_TEMPLATE_ID, site='Site', priority='low'), 'key')
    assert error.value.status == 403
    order = service.create_order(supervisor, CreateOrder(template_id=MOCK_TEMPLATE_ID, site='Site', priority='low'), 'key')
    assert service.list_orders(other) == []
    with pytest.raises(AppError) as error:
        service.assign(other, order.id, Assign(worker_id=worker.id), 'assign')
    assert error.value.status == 404
    with pytest.raises(AppError) as error:
        service.create_order(supervisor, CreateOrder(template_id=UUID(int=999), site='Site', priority='low'), 'unknown')
    assert error.value.status == 404
