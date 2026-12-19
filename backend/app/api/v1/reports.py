from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response

from app.core.security import CurrentProfile
from app.reports.render import render_html, render_pdf
from app.reports.schemas import AuditReference, Report, Review, ReviewResult, Submit

router = APIRouter(tags=['reports'])
Key = Annotated[str, Header(alias='Idempotency-Key')]
PRIVATE = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}


@router.get('/sessions/{session_id}/reports/preview', response_model=Report, operation_id='previewReport')
def preview(session_id: UUID, request: Request, actor: CurrentProfile):
    return request.app.state.report_service.preview(actor, session_id)


@router.post('/sessions/{session_id}/submit', response_model=Report, status_code=201, operation_id='submitReport')
def submit(session_id: UUID, body: Submit, key: Key, request: Request, actor: CurrentProfile):
    return request.app.state.report_service.submit(actor, session_id, body, key)


@router.get('/sessions/{session_id}/reports', response_model=list[Report], operation_id='listReportRevisions')
def history(session_id: UUID, request: Request, actor: CurrentProfile):
    return request.app.state.report_service.history(actor, session_id)


@router.get('/reviews/queue', response_model=list[Report], operation_id='expertReviewQueue')
def queue(request: Request, actor: CurrentProfile):
    return request.app.state.report_service.queue(actor)


@router.get('/reports/{report_id}', response_model=Report, operation_id='getReport')
def get_report(report_id: UUID, request: Request, actor: CurrentProfile, include_review: bool = True):
    return request.app.state.report_service.get(actor, report_id, include_review=include_review)


@router.get('/reports/{report_id}/audit', response_model=list[AuditReference], operation_id='reportAudit')
def audit(report_id: UUID, request: Request, actor: CurrentProfile):
    return request.app.state.report_service.audit(actor, report_id)


@router.get('/reports/{report_id}/html', response_class=Response, operation_id='reportHTML',
            responses={200: {'content': {'text/html': {'schema': {'type': 'string'}}}}})
def html(report_id: UUID, request: Request, actor: CurrentProfile, include_review: bool = True):
    report = request.app.state.report_service.get(actor, report_id, include_review=include_review)
    return Response(render_html(report), media_type='text/html', headers={**PRIVATE,
        'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; sandbox"})


@router.get('/reports/{report_id}/pdf', response_class=Response, operation_id='downloadPDF',
            responses={200: {'content': {'application/pdf': {'schema': {'type': 'string', 'format': 'binary'}}}}})
def pdf(report_id: UUID, request: Request, actor: CurrentProfile, include_review: bool = True):
    report = request.app.state.report_service.get(actor, report_id, include_review=include_review)
    return Response(render_pdf(report), media_type='application/pdf', headers={**PRIVATE,
        'Content-Disposition': f'attachment; filename="dossier-{report.id}-v{report.version}.pdf"'})


@router.post('/reports/{report_id}/review', response_model=ReviewResult, status_code=201, operation_id='reviewReport')
def review(report_id: UUID, body: Review, key: Key, request: Request, actor: CurrentProfile):
    return request.app.state.report_service.review(actor, report_id, body, key)


@router.get('/sessions/{session_id}/evidence/{evidence_id}/original', response_class=Response,
            operation_id='getOriginalEvidence', responses={200: {'content': {
                'application/octet-stream': {'schema': {'type': 'string', 'format': 'binary'}}}}})
def original(session_id: UUID, evidence_id: UUID, request: Request, actor: CurrentProfile):
    data, _ = request.app.state.evidence_service.original(actor, session_id, evidence_id)
    return Response(data, media_type='application/octet-stream', headers={**PRIVATE,
        'Content-Disposition': 'attachment; filename="evidence.bin"'})
