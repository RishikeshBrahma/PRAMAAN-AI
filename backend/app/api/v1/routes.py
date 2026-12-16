from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request

from app.core.errors import AppError, ErrorResponse
from app.core.security import CurrentProfile
from app.schemas.tasks import Assign, CreateOrder, Health, Order, Profile, Session, Template

ERROR_RESPONSES = {code: {'model': ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 429, 503)}
router = APIRouter(responses=ERROR_RESPONSES)
IdempotencyKey = Annotated[str, Header(alias='Idempotency-Key')]


@router.get('/health', response_model=Health, operation_id='health', tags=['system'])
def health(request: Request) -> Health:
    return Health(status='ok', mode=request.app.state.settings.ai_mode)


@router.get('/ready', response_model=Health, operation_id='readiness', tags=['system'])
def readiness(request: Request) -> Health:
    if not request.app.state.mock_secret or not request.app.state.repository.templates():
        raise AppError(503, 'not_ready', 'The local task repository is not ready.')
    return Health(status='ready', mode=request.app.state.settings.ai_mode)


@router.get('/me', response_model=Profile, response_model_exclude_none=True, operation_id='getProfile', tags=['identity'])
def profile(actor: CurrentProfile) -> Profile:
    return actor


@router.get('/templates', response_model=list[Template], operation_id='listTemplates', tags=['tasks'])
def templates(request: Request, actor: CurrentProfile) -> list[Template]:
    return request.app.state.task_service.templates()


@router.post('/work-orders', response_model=Order, status_code=201, operation_id='createOrder', tags=['work orders'])
def create_order(body: CreateOrder, key: IdempotencyKey, request: Request, actor: CurrentProfile) -> Order:
    return request.app.state.task_service.create_order(actor, body, key)


@router.get('/work-orders', response_model=list[Order], operation_id='listOrders', tags=['work orders'])
def orders(request: Request, actor: CurrentProfile) -> list[Order]:
    return request.app.state.task_service.list_orders(actor)


@router.get('/work-orders/my', response_model=list[Order], operation_id='myOrders', tags=['work orders'])
def my_orders(request: Request, actor: CurrentProfile) -> list[Order]:
    return request.app.state.task_service.list_orders(actor, mine=True)


@router.post('/work-orders/{order_id}/assign', response_model=Order, operation_id='assignOrder', tags=['work orders'])
def assign_order(order_id: UUID, body: Assign, key: IdempotencyKey, request: Request, actor: CurrentProfile) -> Order:
    return request.app.state.task_service.assign(actor, order_id, body, key)


@router.post('/work-orders/{order_id}/start', response_model=Session, response_model_exclude_none=True, operation_id='startSession', tags=['sessions'])
def start_session(order_id: UUID, key: IdempotencyKey, request: Request, actor: CurrentProfile) -> Session:
    return request.app.state.task_service.start(actor, order_id, key)


@router.get('/sessions/{session_id}', response_model=Session, response_model_exclude_none=True, operation_id='getSession', tags=['sessions'])
def get_session(session_id: UUID, request: Request, actor: CurrentProfile) -> Session:
    return request.app.state.task_service.get_session(actor, session_id)
