from datetime import datetime, timezone
from uuid import UUID, uuid5, NAMESPACE_URL

from app.ai.observability import observed
from app.core.errors import AppError
from app.intelligence import workflow
from app.reports.schemas import (AuditReference, EvidenceReference, Report, Review, ReviewResult,
                                 Submit, TemplateReference)
from app.schemas.tasks import Action, Profile, Session
from app.services.intelligence import IntelligenceService
from app.services.tasks import TaskService

LIMITATIONS = (
    'This dossier records evidence and deterministic checks for human review.',
    'It does not certify safety or provide professional, medical, legal or financial decisions.',
)


class ReportService:
    def __init__(self, tasks: TaskService, intelligence: IntelligenceService):
        self.tasks, self.intelligence = tasks, intelligence
        self.obs = intelligence.observability
        self.repo = tasks.repository

    @observed('dossier.generate')
    def _build(self, actor: Profile, sid: UUID, session: Session, *, submitted: bool) -> Report:
        order = self.tasks._order(session.order_id).order
        template, _, _ = self.intelligence._template(session)
        snapshot = self.repo.snapshot(sid, session.revision)
        if snapshot is None:
            raise AppError(409, 'snapshot_unavailable', 'The current intelligence snapshot is unavailable.')
        observations = self.repo.observations(sid)
        # Preserve provenance while omitting raw OCR text from the dossier.
        observations = [o.model_copy(update={'provenance': o.provenance.model_copy(update={'recognized_text': None})})
                        if o.provenance else o for o in observations]
        records = self.repo.session_evidence(sid)
        evidence = tuple(EvidenceReference(id=r.evidence.id, modality=r.evidence.modality, sha256=r.sha256,
            quality_status=(r.quality or {}).get('status'),
            quality_signals=tuple(s for s in (r.quality or {}).get('signals', []) if isinstance(s, str)))
            for r in records)
        ids = {sid, order.id, *(o.id for o in observations), *(e.id for e in evidence)}
        previous = self.repo.reports(sid)
        ids.update(r.id for r in previous)
        audit = tuple(self.repo.audit_references(ids))
        version = len(previous) + 1
        complete = session.completed == session.required and not snapshot.issues and session.status == 'ready_for_review'
        limitations = LIMITATIONS + ((session.next_action.reason,) if session.status == 'escalated' and session.next_action else ())
        return Report(id=uuid5(NAMESPACE_URL, f'pramaan:dossier:{sid}:{version}'), session_id=sid,
            order_id=order.id, version=version, status='submitted' if submitted else 'preview',
            complete=complete, created_at=datetime.now(timezone.utc), worker_id=order.worker_id,
            reviewer_id=order.reviewer_id, template=TemplateReference(id=template.id, version=template.version,
                name=template.name, simulated=template.simulated), session=session, observations=tuple(observations),
            evidence=evidence, snapshot=snapshot,
            unresolved=tuple(f'{i.field_key}: {i.code}' for i in snapshot.issues),
            authority_limitations=limitations, audit=audit)

    def preview(self, actor: Profile, sid: UUID) -> Report:
        with self.repo.transaction():
            session = self.tasks.get_session(actor, sid)
            session = self.repo.lock_session(sid)
            return self._build(actor, sid, session, submitted=False)

    def submit(self, actor: Profile, sid: UUID, body: Submit, key: str) -> Report:
        self.tasks.require_worker_session(actor, sid)
        def create():
            self.tasks.require_worker_session(actor, sid)
            session = self.repo.lock_session(sid)
            self.tasks.require_worker_session(actor, sid)
            order_record = self.tasks._order(session.order_id)
            order = order_record.order
            if session.revision != body.expected_revision:
                raise AppError(409, 'revision_conflict', 'Session revision has changed.')
            if not order.reviewer_id or order.reviewer_id in {actor.id, order_record.created_by}:
                raise AppError(409, 'reviewer_required', 'An independent assigned expert is required.')
            if session.status != 'ready_for_review' and not (session.status == 'escalated' and body.allow_unresolved):
                raise AppError(409, 'invalid_state', 'Complete the task or explicitly submit an escalated session.')
            previous = self.repo.reports(sid)
            if previous and (review := self.repo.review(previous[-1].id)) and review.outcome == 'escalated':
                raise AppError(409, 'invalid_state', 'An escalated expert review requires authorized resolution.')
            report = self._build(actor, sid, session, submitted=True)
            if not report.complete and not body.allow_unresolved:
                raise AppError(409, 'unresolved_evidence', 'Unresolved evidence requires explicit escalation.')
            if not report.complete and session.status != 'escalated':
                raise AppError(409, 'unresolved_evidence', 'Only escalated sessions may be submitted unresolved.')
            status = workflow.transition(session.status, 'submitted', human_submission=True)
            updated = session.model_copy(update={'status': status, 'revision': session.revision + 1})
            self.repo.save_report(report)
            self.repo.save_session(updated)
            self.repo.save_snapshot(sid, updated.revision, report.snapshot)
            return report
        return self.tasks.once(actor, 'submitReport', key, [str(sid), body.model_dump()], create)

    def get(self, actor: Profile, rid: UUID, *, include_review: bool = True) -> Report:
        report = self.repo.report(rid)
        if not report:
            raise AppError(404, 'not_found', 'Dossier not found.')
        self.tasks.get_session(actor, report.session_id)
        return report.model_copy(update={'review': self.repo.review(rid)}) if include_review else report

    def history(self, actor: Profile, sid: UUID) -> list[Report]:
        self.tasks.get_session(actor, sid)
        return [r.model_copy(update={'review': self.repo.review(r.id)}) for r in self.repo.reports(sid)]

    def queue(self, actor: Profile) -> list[Report]:
        self.tasks._role(actor, 'expert')
        result = []
        for order in self.tasks.list_orders(actor, mine=True):
            session = self.repo.session_for_order(order.id)
            if session and session.status == 'submitted':
                reports = self.repo.reports(session.id)
                if reports and reports[-1].reviewer_id == actor.id:
                    result.append(reports[-1])
        return result

    @observed('expert.review')
    def review(self, actor: Profile, rid: UUID, body: Review, key: str) -> ReviewResult:
        self.tasks._role(actor, 'expert')
        report = self.get(actor, rid)
        if report.reviewer_id != actor.id or report.worker_id == actor.id:
            raise AppError(403, 'forbidden', 'An independent assigned expert is required.')
        def record():
            self.tasks.get_session(actor, report.session_id)
            session = self.repo.lock_session(report.session_id)
            order = self.tasks._order(session.order_id)
            if order.order.reviewer_id != actor.id or order.order.worker_id == actor.id or order.created_by == actor.id:
                raise AppError(403, 'forbidden', 'An independent assigned expert is required.')
            latest = self.repo.reports(session.id)
            if (session.status != 'submitted' or session.revision != body.expected_session_revision or
                not latest or latest[-1].id != rid or report.version != body.expected_revision or self.repo.review(rid)):
                raise AppError(409, 'revision_conflict', 'This dossier is no longer awaiting review.')
            obs_ids = {o.id for o in report.observations}
            evidence_ids = {e.id for e in report.evidence}
            if any(not set(r.observation_ids) <= obs_ids or not set(r.evidence_ids) <= evidence_ids for r in body.remarks):
                raise AppError(422, 'invalid_source', 'Review references must belong to this dossier.')
            status = workflow.transition(session.status, body.outcome, human_review=True)
            updated = session.model_copy(update={'status': status,
                'revision': session.revision + 1,
                'next_action': Action(type='ask', instruction='Review the requested corrections.',
                                      reason='Expert requested rework.') if body.outcome == 'rework_requested' else
                               Action(type='escalate', instruction='Request qualified review.',
                                      reason='Expert escalation.') if body.outcome == 'escalated' else None})
            from uuid import uuid4
            result = ReviewResult(id=uuid4(), report_id=rid, session_id=session.id, reviewer_id=actor.id,
                outcome=body.outcome, remarks=body.remarks, created_at=datetime.now(timezone.utc),
                session_revision=updated.revision)
            snapshot = self.repo.snapshot(session.id, session.revision)
            if snapshot is None:
                raise AppError(409, 'snapshot_unavailable', 'The current intelligence snapshot is unavailable.')
            self.repo.save_review(result)
            self.repo.save_session(updated)
            self.repo.save_snapshot(session.id, updated.revision, snapshot)
            return result
        return self.tasks.once(actor, 'reviewReport', key, [str(rid), body.model_dump()], record)

    def audit(self, actor: Profile, rid: UUID) -> list[AuditReference]:
        report = self.get(actor, rid)
        ids = {report.id, report.session_id, report.order_id, *(o.id for o in report.observations),
               *(e.id for e in report.evidence)}
        if report.review:
            ids.add(report.review.id)
        return self.repo.audit_references(ids)
