import logging
import secrets
import time
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.routes import router
from app.api.v1.reports import router as report_router
from app.ai.observability import Observability
from app.ai.trajectdb_runtime import TrajectDBTraceStore
from app.ai.providers.health import HealthRegistry, MemoryHealthStore
from app.ai.providers.health_postgres import PostgresHealthStore
from app.ai.providers.router import ProviderRouter, Registration
from app.ai.providers.text import text_registrations
from app.ai.providers.freemodel import freemodel_registrations
from app.ai.providers.freemodel_budget import PostgresBudget
from app.ai.speech.sarvam import speech_registrations
from app.ai.vision.ocr import TesseractOCR
from app.ai.vision.providers import vision_registrations
from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorResponse
from app.core.logging import configure_logging
from app.core.security import SupabaseVerifier
from app.database.engine import make_engine, make_session_factory
from app.repositories.base import TaskRepository
from app.repositories.mock import InMemoryTaskRepository
from app.repositories.postgres import PostgresTaskRepository
from app.orchestration.graph import WorkflowService
from app.services.evidence import EvidenceService
from app.privacy import redact
from app.services.documents import DocumentService
from app.services.intelligence import IntelligenceService
from app.services.reports import ReportService
from app.services.speech import SpeechService
from app.services.vision import ImageService
from app.services.tasks import TaskService
from app.storage.private import EvidenceStorage, MemoryEvidenceStorage, SupabasePrivateStorage

logger = logging.getLogger('pramaan.api')


def create_app(settings: Settings | None = None, repository: TaskRepository | None = None,
               storage: EvidenceStorage | None = None, provider_registrations: tuple[Registration, ...] = (),
               trajectory_store: TrajectDBTraceStore | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    engine = None
    if repository is None:
        if settings.persistence_mode == 'postgres':
            engine = make_engine(settings)
            repository = PostgresTaskRepository(make_session_factory(engine), allow_simulated=settings.app_env in {'local', 'test'})
        else:
            repository = InMemoryTaskRepository()
    if storage is None:
        storage = SupabasePrivateStorage(settings) if settings.auth_mode == 'supabase' else MemoryEvidenceStorage()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.observability.close()
        if engine is not None:
            engine.dispose()

    app = FastAPI(title='PRAMAAN AI API', version='1.1.0', description='PRAMAAN backend API', lifespan=lifespan)
    app.state.settings = settings
    app.state.trajectdb_trace_store = trajectory_store or TrajectDBTraceStore.from_settings(settings)
    app.state.observability = Observability.from_settings(settings, app.state.trajectdb_trace_store)
    app.state.repository = repository
    health_store = PostgresHealthStore(repository.factory) if isinstance(repository, PostgresTaskRepository) else MemoryHealthStore()
    freemodel_budget = None
    if (isinstance(repository, PostgresTaskRepository) and settings.freemodel_cycle_anchor is not None
            and settings.freemodel_initial_used_tokens is not None):
        freemodel_budget = PostgresBudget(repository.factory, settings.freemodel_cycle_anchor,
                                          settings.freemodel_initial_used_tokens)
    app.state.provider_router = ProviderRouter(settings, HealthRegistry(health_store,
        rate_seconds=settings.provider_rate_cooldown_seconds,
        degraded_seconds=settings.provider_degraded_cooldown_seconds,
        grace_seconds=settings.provider_probe_grace_seconds), provider_registrations or
        (text_registrations(settings) + speech_registrations(settings) + vision_registrations(settings)
         + freemodel_registrations(settings, freemodel_budget)),
        app.state.observability)
    app.state.task_service = TaskService(repository)
    app.state.intelligence_service = IntelligenceService(repository, app.state.task_service, app.state.observability)
    app.state.report_service = ReportService(app.state.task_service, app.state.intelligence_service)
    app.state.mock_secret = settings.mock_jwt_secret.get_secret_value() if settings.mock_jwt_secret else secrets.token_urlsafe(48)
    if settings.auth_mode == 'supabase':
        if not settings.supabase_jwt_issuer or not settings.supabase_jwks_url:
            raise ValueError('Supabase verification configuration is incomplete')
        app.state.verifier = SupabaseVerifier(settings.supabase_jwt_issuer, settings.supabase_jwt_audience, settings.supabase_jwks_url)
    app.state.storage = storage
    app.state.evidence_service = EvidenceService(repository, app.state.task_service, storage, settings.max_upload_bytes,
                                                 app.state.observability, settings.pdf_max_pages,
                                                  app.state.intelligence_service)
    app.state.speech_service = SpeechService(repository, app.state.task_service, app.state.intelligence_service,
                                             storage, app.state.provider_router)
    app.state.image_service = ImageService(repository, app.state.task_service, app.state.intelligence_service,
                                          storage, app.state.provider_router, TesseractOCR(settings), settings)
    app.state.document_service = DocumentService(repository, app.state.task_service, app.state.intelligence_service,
        storage, app.state.provider_router, TesseractOCR(settings), settings)
    app.state.workflow_service = WorkflowService(app.state.task_service, app.state.intelligence_service,
        app.state.speech_service, app.state.image_service, app.state.document_service, app.state.observability)

    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_allowed_origins,
                       allow_credentials=False, allow_methods=['GET', 'POST', 'OPTIONS'],
                       allow_headers=['Authorization', 'Content-Type', 'Idempotency-Key'],
                       expose_headers=['X-Request-ID'])

    @app.middleware('http')
    async def request_context(request: Request, call_next):
        request.state.request_id = str(uuid4())
        started = time.monotonic()
        try:
            length = request.headers.get('content-length')
            if length and length.isdigit() and int(length) > settings.max_upload_bytes + 1_048_576:
                response = error_response(request, 413, 'invalid_size', 'Request exceeds the upload limit.')
            else:
                session_id = None
                parts = request.url.path.split('/')
                if 'sessions' in parts:
                    index = parts.index('sessions')
                    if len(parts) > index + 1:
                        try:
                            session_id = UUID(parts[index + 1])
                        except ValueError:
                            pass
                if session_id is None:
                    response = await call_next(request)
                else:
                    with app.state.observability.session_trace(session_id):
                        response = await call_next(request)
        except Exception as exc:
            logger.error('request_id=%s unhandled_error_type=%s', request.state.request_id, type(exc).__name__)
            response = error_response(request, 500, 'internal_error', 'An unexpected error occurred.')
        response.headers['X-Request-ID'] = request.state.request_id
        if '/speech/' in request.url.path or '/images/' in request.url.path or '/documents/' in request.url.path:
            response.headers['Cache-Control'] = 'no-store'
        route = request.scope.get('route')
        logger.info('request_id=%s method=%s route=%s status=%s duration_ms=%.1f',
                    request.state.request_id, request.method, getattr(route, 'path', 'unmatched'),
                    response.status_code, (time.monotonic() - started) * 1000)
        return response

    def error_response(request: Request, status: int, code: str, message: str, details=None) -> JSONResponse:
        request_id = getattr(request.state, 'request_id', str(uuid4()))
        body = ErrorResponse(code=code, message=message, request_id=request_id, details=details)
        headers = {'X-Request-ID': request_id}
        if status == 401:
            headers['WWW-Authenticate'] = 'Bearer'
        return JSONResponse(status_code=status, content=body.model_dump(exclude_none=True), headers=headers)

    @app.exception_handler(AppError)
    async def application_error(request: Request, exc: AppError):
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = []
        for error in exc.errors():
            location = list(error['loc'])
            if error['type'] == 'extra_forbidden' and location:
                location[-1] = 'unknown_field'
            location = [redact(part)[0] if isinstance(part, str) else part for part in location]
            errors.append({'location': location, 'type': error['type']})
        return error_response(request, 422, 'validation_error', 'Request validation failed.', {'errors': errors})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error_response(request, exc.status_code, 'http_error', 'The requested operation is unavailable.')

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.error('request_id=%s unhandled_error_type=%s', getattr(request.state, 'request_id', 'unknown'), type(exc).__name__)
        return error_response(request, 500, 'internal_error', 'An unexpected error occurred.')

    app.include_router(router, prefix=settings.api_prefix)
    app.include_router(report_router, prefix=settings.api_prefix)
    return app


app = create_app()
