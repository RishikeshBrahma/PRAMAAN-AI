from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Header, Request, Response, UploadFile

from app.ai.observability import DiagnosticsReport
from app.ai.trajectdb_runtime import RuntimeSessionTrace, TraceStoreUnavailable
from app.core.errors import AppError, ErrorResponse
from app.core.security import CurrentProfile
from app.schemas.tasks import Assign, AssignReviewer, CreateOrder, Evidence, Health, Order, Profile, Session, Template, TextEvidence
from app.schemas.tasks import Action
from app.intelligence.schemas import Confirmation, Graph, Observation, ObservationInput
from app.services.speech import ExtractSpeech, ExtractText, Speak, SpeechOptions, SpeechSuggestions, Transcript
from app.services.vision import ImageAnalysis, ImageOptions
from app.services.documents import DocumentAnalysis, DocumentOptions
from app.orchestration.state import WorkflowCommand, WorkflowResult
from app.services.copilot import CopilotAnswer, CopilotQuestion, answer_question

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {code: {'model': ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 429, 503)}
router = APIRouter(responses=ERROR_RESPONSES)
IdempotencyKey = Annotated[str, Header(alias='Idempotency-Key')]


@router.post('/sessions/{session_id}/copilot', response_model=CopilotAnswer,
             operation_id='askTaskCopilot', tags=['copilot'])
def task_copilot(session_id: UUID, body: CopilotQuestion, request: Request,
                 response: Response, actor: CurrentProfile) -> CopilotAnswer:
    response.headers['Cache-Control'] = 'no-store'
    return answer_question(request.app.state.intelligence_service, actor, session_id, body)


@router.get('/health', response_model=Health, operation_id='health', tags=['system'])
def health(request: Request) -> Health:
    return Health(status='ok', mode=request.app.state.settings.ai_mode)


@router.get('/ready', response_model=Health, operation_id='readiness', tags=['system'])
def readiness(request: Request) -> Health:
    if not request.app.state.repository.ready() or not request.app.state.storage.ready():
        raise AppError(503, 'not_ready', 'The task repository or private storage is not ready.')
    if request.app.state.settings.auth_mode == 'supabase' and not request.app.state.verifier.ready():
        raise AppError(503, 'not_ready', 'Authentication signing keys are unavailable.')
    return Health(status='ready', mode=request.app.state.settings.ai_mode)


@router.get('/me', response_model=Profile, response_model_exclude_none=True, operation_id='getProfile', tags=['identity'])
def profile(actor: CurrentProfile) -> Profile:
    return actor


@router.get('/provider-diagnostics', response_model=DiagnosticsReport, operation_id='providerDiagnostics', tags=['system'])
def provider_diagnostics(request: Request, actor: CurrentProfile) -> DiagnosticsReport:
    if actor.role != 'admin':
        raise AppError(403, 'forbidden', 'Administrator access is required.')
    return request.app.state.provider_router.diagnostics()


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


@router.post('/work-orders/{order_id}/reviewer', response_model=Order, operation_id='assignReviewer', tags=['work orders'])
def assign_reviewer(order_id: UUID, body: AssignReviewer, key: IdempotencyKey, request: Request, actor: CurrentProfile) -> Order:
    return request.app.state.task_service.assign_reviewer(actor, order_id, body, key)


@router.post('/work-orders/{order_id}/start', response_model=Session, response_model_exclude_none=True, operation_id='startSession', tags=['sessions'])
def start_session(order_id: UUID, key: IdempotencyKey, request: Request, actor: CurrentProfile) -> Session:
    return request.app.state.task_service.start(actor, order_id, key)


@router.get('/sessions/{session_id}', response_model=Session, response_model_exclude_none=True, operation_id='getSession', tags=['sessions'])
def get_session(session_id: UUID, request: Request, actor: CurrentProfile) -> Session:
    return request.app.state.task_service.get_session(actor, session_id)


@router.get('/sessions/{session_id}/trace', response_model=RuntimeSessionTrace,
            operation_id='getSessionTrace', tags=['workflow'])
def session_trace(session_id: UUID, request: Request, actor: CurrentProfile) -> RuntimeSessionTrace:
    if actor.role != 'admin':
        raise AppError(403, 'forbidden', 'Administrator access is required.')
    request.app.state.task_service.get_session(actor, session_id)
    store = request.app.state.trajectdb_trace_store
    if not store.enabled:
        raise AppError(503, 'tracing_disabled', 'Local workflow tracing is disabled.')
    try:
        rows = store.query(session_id)
        spans = [store.public_span(row) for row in rows]
        return RuntimeSessionTrace(trace_id=session_id, spans=spans)
    except TraceStoreUnavailable:
        raise AppError(503, 'trace_unavailable', 'The local workflow trace is unavailable.') from None


@router.post('/sessions/{session_id}/workflow', response_model=WorkflowResult,
             operation_id='runWorkflowEvent', tags=['workflow'])
def workflow_event(session_id: UUID, body: WorkflowCommand, key: IdempotencyKey,
                   request: Request, actor: CurrentProfile) -> WorkflowResult:
    return request.app.state.workflow_service.run(actor, session_id, body, key)


@router.post('/sessions/{session_id}/evidence', response_model=Evidence, response_model_exclude_none=True,
             status_code=202, operation_id='uploadEvidence', tags=['evidence'])
def upload_evidence(session_id: UUID, request: Request, actor: CurrentProfile, key: IdempotencyKey,
                    file: Annotated[UploadFile, File()], modality: Annotated[Literal['audio', 'image', 'document'], Form()],
                    field_keys: Annotated[list[str] | None, Form()] = None,
                    purpose: Annotated[Literal['task_evidence', 'human_correction'], Form()] = 'task_evidence') -> Evidence:
    data = file.file.read(request.app.state.settings.max_upload_bytes + 1)
    return request.app.state.evidence_service.ingest(actor, session_id, key, modality, data,
                                                      declared_mime=file.content_type, field_keys=field_keys, purpose=purpose)


@router.post('/sessions/{session_id}/text', response_model=Evidence, response_model_exclude_none=True,
             status_code=202, operation_id='textEvidence', tags=['evidence'])
def text_evidence(session_id: UUID, body: TextEvidence, request: Request, actor: CurrentProfile, key: IdempotencyKey) -> Evidence:
    return request.app.state.evidence_service.ingest(actor, session_id, key, 'text', body.text.encode('utf-8'), text=True,
                                                      field_keys=body.field_keys, purpose=body.purpose)


@router.get('/sessions/{session_id}/evidence/{evidence_id}', response_model=Evidence, response_model_exclude_none=True,
            operation_id='getEvidence', tags=['evidence'])
def get_evidence(session_id: UUID, evidence_id: UUID, request: Request, actor: CurrentProfile) -> Evidence:
    return request.app.state.evidence_service.get(actor, session_id, evidence_id)


@router.get('/sessions/{session_id}/images/{image_id}/quality', response_model=dict,
            operation_id='imageQuality', tags=['vision'])
def image_quality(session_id: UUID, image_id: UUID, request: Request, actor: CurrentProfile) -> dict:
    return request.app.state.image_service.quality(actor, session_id, image_id)


@router.post('/sessions/{session_id}/images/{image_id}/analyze', response_model=ImageAnalysis,
             operation_id='analyzeImage', tags=['vision'])
def analyze_image(session_id: UUID, image_id: UUID, body: ImageOptions,
                  request: Request, actor: CurrentProfile) -> ImageAnalysis:
    return request.app.state.image_service.analyze(actor, session_id, image_id, body)


@router.get('/sessions/{session_id}/documents/{document_id}/status', response_model=dict,
            operation_id='documentStatus', tags=['documents'])
def document_status(session_id: UUID, document_id: UUID, request: Request, actor: CurrentProfile) -> dict:
    return request.app.state.document_service.status(actor, session_id, document_id)


@router.get('/sessions/{session_id}/documents/{document_id}/original', response_class=Response,
            responses={200: {'content': {'application/pdf': {'schema': {'type': 'string', 'format': 'binary'}}}}},
            operation_id='getOriginalDocument', tags=['documents'])
def original_document(session_id: UUID, document_id: UUID, request: Request, actor: CurrentProfile) -> Response:
    data = request.app.state.document_service.original(actor, session_id, document_id)
    return Response(data, media_type='application/pdf', headers={'Cache-Control': 'no-store',
        'Content-Disposition': 'attachment; filename="evidence.pdf"', 'X-Content-Type-Options': 'nosniff'})


@router.post('/sessions/{session_id}/documents/{document_id}/analyze', response_model=DocumentAnalysis,
             operation_id='analyzeDocument', tags=['documents'])
def analyze_document(session_id: UUID, document_id: UUID, body: DocumentOptions,
                     request: Request, actor: CurrentProfile) -> DocumentAnalysis:
    return request.app.state.document_service.analyze(actor, session_id, document_id, body)


@router.get('/sessions/{session_id}/observations', response_model=list[Observation],
            operation_id='listObservations', tags=['intelligence'])
def observations(session_id: UUID, request: Request, actor: CurrentProfile) -> list[Observation]:
    return request.app.state.intelligence_service.observations(actor, session_id)


@router.post('/sessions/{session_id}/observations', response_model=Observation, status_code=201,
             operation_id='recordObservation', tags=['intelligence'])
def record_observation(session_id: UUID, body: ObservationInput, key: IdempotencyKey,
                       request: Request, actor: CurrentProfile) -> Observation:
    return request.app.state.intelligence_service.record(actor, session_id, body, key)


@router.get('/sessions/{session_id}/evidence-graph', response_model=Graph,
            operation_id='getGraph', tags=['intelligence'])
def evidence_graph(session_id: UUID, request: Request, actor: CurrentProfile) -> Graph:
    return request.app.state.intelligence_service.graph(actor, session_id)


@router.get('/sessions/{session_id}/next-action', response_model=Action | None,
            operation_id='nextAction', tags=['intelligence'])
def next_action(session_id: UUID, request: Request, actor: CurrentProfile) -> Action | None:
    return request.app.state.task_service.get_session(actor, session_id).next_action


@router.post('/sessions/{session_id}/confirmations', response_model=Session,
             operation_id='confirmObservation', tags=['intelligence'])
def confirm_observation(session_id: UUID, body: Confirmation, key: IdempotencyKey,
                        request: Request, actor: CurrentProfile) -> Session:
    return request.app.state.intelligence_service.confirm(actor, session_id, body, key)


@router.post('/sessions/{session_id}/speech/transcriptions/{audio_id}', response_model=Transcript,
             operation_id='transcribeSpeech', tags=['speech'])
def transcribe_speech(session_id: UUID, audio_id: UUID, body: SpeechOptions, key: IdempotencyKey,
                      request: Request, actor: CurrentProfile) -> Transcript:
    return request.app.state.speech_service.transcribe(actor, session_id, audio_id, body, key)


@router.get('/sessions/{session_id}/speech/transcripts/{transcript_id}', response_model=Transcript,
            operation_id='getSpeechTranscript', tags=['speech'])
def get_speech_transcript(session_id: UUID, transcript_id: UUID, request: Request, actor: CurrentProfile) -> Transcript:
    return request.app.state.speech_service.transcript(actor, session_id, transcript_id)


@router.post('/sessions/{session_id}/speech/extract', response_model=SpeechSuggestions,
             operation_id='extractSpeech', tags=['speech'])
def extract_speech(session_id: UUID, body: ExtractSpeech, request: Request, actor: CurrentProfile) -> SpeechSuggestions:
    return request.app.state.speech_service.extract(actor, session_id, body)


@router.post('/sessions/{session_id}/text/extract', response_model=SpeechSuggestions,
             operation_id='extractTextEvidence', tags=['intelligence'])
def extract_text_evidence(session_id: UUID, body: ExtractText, request: Request, actor: CurrentProfile) -> SpeechSuggestions:
    return request.app.state.speech_service.extract_text(actor, session_id, body)


@router.post('/sessions/{session_id}/speech/synthesize', response_class=Response,
             responses={200: {'content': {'audio/wav': {'schema': {'type': 'string', 'format': 'binary'}}}}},
             operation_id='synthesizeSpeech', tags=['speech'])
def synthesize_speech(session_id: UUID, body: Speak, request: Request, actor: CurrentProfile) -> Response:
    return Response(request.app.state.speech_service.speak(actor, session_id, body),
                    media_type='audio/wav', headers={'Cache-Control': 'no-store'})
