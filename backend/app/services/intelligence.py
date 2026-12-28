from time import monotonic
from uuid import UUID, uuid4

from app.ai.observability import Observability, observed
from app.core.errors import AppError
from app.intelligence import contradiction, engine, planner, validation, workflow
from app.intelligence.normalization import normalize
from app.intelligence.schemas import Confirmation, ExtractionProvenance, FieldSpec, Graph, Issue, Observation, ObservationInput, Snapshot
from app.intelligence.validation import RuleSpec
from app.repositories.base import TaskRepository
from app.privacy import reject_sensitive, source_fields, task_policy
from app.schemas.tasks import Action, Profile, Session
from app.services.tasks import TaskService


def _snapshot_trace_outcome(snapshot: Snapshot) -> tuple[str, str | None]:
    codes = {issue.code for issue in snapshot.issues}
    if 'contradiction' in codes:
        return 'contradiction', 'contradiction'
    if codes & {'missing', 'source_required'}:
        return 'missing_evidence', 'missing' if 'missing' in codes else 'source_required'
    if codes & {'invalid', 'rule_fail'}:
        return 'validation_failure', 'invalid' if 'invalid' in codes else 'rule_fail'
    if snapshot.issues:
        return 'needs_review', 'rule_unknown' if 'rule_unknown' in codes else next(iter(sorted(codes)), None)
    return 'success', None


class IntelligenceService:
    def __init__(self, repository: TaskRepository, tasks: TaskService, observability: Observability | None = None):
        self.repository, self.tasks = repository, tasks
        self.observability = observability or Observability()

    def _evaluate(self, fields, rules, observations):
        with self.observability.span('intelligence.evaluate', {'attempts': len(observations)}) as annotate:
            try:
                with self.observability.operation('evidence.graph'):
                    def traced_contradictions(field, active):
                        with self.observability.span('validation.contradiction',
                                {'node': 'deterministic_validation'}) as step:
                            started = monotonic()
                            issues = contradiction.detect(field, active)
                            step({'outcome': 'contradiction' if issues else 'success',
                                  'validation': 'invalid' if issues else 'valid',
                                  'code': 'contradiction' if issues else None,
                                  'duration_ms': (monotonic() - started) * 1000})
                            return issues

                    def traced_rule(rule, canonical, specs):
                        started = monotonic()
                        with self.observability.span('validation.rule', {
                                'node': 'deterministic_validation', 'validation_code': rule.id}) as step:
                            try:
                                result = validation.validate(rule, canonical, specs)
                            except Exception:
                                step({'outcome': 'validation_failure', 'validation': 'invalid', 'code': 'rule_fail'})
                                raise
                            outcome = ('success' if result.outcome == 'pass' else
                                       'validation_failure' if result.outcome == 'fail' else 'needs_review')
                            step({'outcome': outcome, 'validation': 'valid' if result.outcome == 'pass' else 'invalid',
                                  'code': 'rule_fail' if result.outcome == 'fail' else
                                          'rule_unknown' if result.outcome == 'unknown' else rule.id,
                                  'duration_ms': (monotonic() - started) * 1000})
                            return result

                    result = engine.evaluate(fields, rules, observations,
                        validate_rule=traced_rule, detect_contradictions=traced_contradictions)
            except ValueError:
                annotate({'outcome': 'validation_failure', 'validation': 'invalid', 'code': 'invalid'})
                raise
            outcome, code = _snapshot_trace_outcome(result)
            annotate({'outcome': outcome, 'code': code,
                      'validation': 'invalid' if result.issues else 'valid'})
            return result

    def _template(self, session: Session):
        order = self.repository.order(session.order_id)
        if order is None:
            raise AppError(404, 'not_found', 'Work order not found.')
        template = next((t for t in self.repository.templates() if t.id == order.order.template_id), None)
        if not template:
            raise AppError(409, 'template_unavailable', 'Task template is unavailable.')
        try:
            fields = [FieldSpec.model_validate(f) for f in template.fields]
            rules = [RuleSpec.model_validate(r) for r in template.rules]
            engine.validate_fields(fields)
            if len({f.key for f in fields}) != len(fields) or any(k not in {f.key for f in fields} for r in rules for k in r.inputs):
                raise ValueError
            return template, fields, rules
        except ValueError:
            raise AppError(409, 'invalid_template', 'Task template configuration is invalid.') from None

    def observations(self, actor: Profile, session_id: UUID) -> list[Observation]:
        self.tasks.get_session(actor, session_id)
        return self.repository.observations(session_id)

    def graph(self, actor: Profile, session_id: UUID) -> Graph:
        session = self.tasks.get_session(actor, session_id)
        _, fields, rules = self._template(session)
        return self._evaluate(fields, rules, self.repository.observations(session_id)).graph

    def _failed_images(self, session_id, observations):
        # Poor images cannot become observations. Count distinct retained
        # uploads since the last confirmed revision for each selected field.
        confirmed = {}
        for obs in observations:
            if obs.status == 'confirmed':
                confirmed[obs.field_key] = max(confirmed.get(obs.field_key, 0), obs.revision)
        counts = {}
        seen = set()
        for record in self.repository.session_evidence(session_id):
            quality = record.quality or {}
            if (record.evidence.modality != 'image' or quality.get('status') != 'poor'
                    or quality.get('duplicate_of') or record.sha256 in seen):
                continue
            seen.add(record.sha256)
            for key in quality.get('policy_fields', ()):
                if quality.get('field_revision', {}).get(key, 0) >= confirmed.get(key, 0):
                    counts[key] = counts.get(key, 0) + 1
        return counts

    def _recompute(self, session: Session, observations: list[Observation]) -> Session:
        template, fields, rules = self._template(session)
        snapshot = self._evaluate(fields, rules, observations)
        try:
            with self.observability.operation('evidence.plan'):
                action, snapshot = planner.plan_snapshot(
                    template.actions, fields, snapshot, observations,
                    permitted_modalities=task_policy(template).modalities,
                    failed_images=self._failed_images(session.id, observations))
        except (ValueError, TypeError):
            raise AppError(409, 'invalid_template', 'Task action configuration is invalid.') from None
        target = workflow.assessed_state(unresolved=bool(snapshot.issues), escalate=bool(action and action.type == 'escalate'))
        try:
            workflow.transition(session.status, target)
        except ValueError:
            raise AppError(409, 'invalid_state', 'Session cannot be updated in its current state.') from None
        updated = session.model_copy(update={'status': target, 'revision': session.revision + 1,
            'completed': sum(f.required and f.key in snapshot.canonical for f in fields),
            'required': sum(f.required for f in fields), 'next_action': action,
            'issues': [i.model_dump(mode='json') for i in snapshot.issues]})
        self.repository.save_session(updated)
        self.repository.save_snapshot(updated.id, updated.revision, snapshot)
        return updated

    @observed('observation.record')
    def record(self, actor: Profile, session_id: UUID, body: ObservationInput, key: str,
               provenance: ExtractionProvenance | None = None) -> Observation:
        self.tasks.require_worker_session(actor, session_id)

        def create():
            self.tasks.require_worker_session(actor, session_id)
            session = self.repository.lock_session(session_id)
            if not session or session.status in {'escalated', 'submitted', 'reviewed'}:
                raise AppError(409, 'invalid_state', 'Session cannot accept observations.')
            template, fields, _ = self._template(session)
            with self.observability.operation('privacy.validate'):
                policy = task_policy(template)
                policy.fields([body.field_key])
                if provenance is None:
                    policy.require_method('manual')
                reject_sensitive(body.raw_value, body.unit, *body.context.model_dump().values())
            field = next((f for f in fields if f.key == body.field_key), None)
            if field is None:
                raise AppError(422, 'unknown_field', 'Field is not in the task template.')
            history = self.repository.observations(session_id)
            if field.prerequisites:
                _, _, rules = self._template(session)
                completed = self._evaluate(fields, rules, history).canonical
                if not set(field.prerequisites) <= completed.keys():
                    raise AppError(409, 'prerequisite_required', 'Complete prerequisite fields first.')
            seen = set()
            quality = []
            for source in body.sources:
                evidence = self.repository.evidence(source.evidence_id)
                if (not evidence or evidence.evidence.session_id != session_id or
                    evidence.evidence.modality != source.modality or source.evidence_id in seen):
                    raise AppError(422, 'invalid_source', 'Evidence source is unavailable or mismatched.')
                source_fields(evidence, [body.field_key])
                policy.fields([body.field_key], source.modality)
                if source.modality == 'document' and source.locator is not None:
                    count = (evidence.quality or {}).get('page_count')
                    if (not source.locator.startswith('page:') or not source.locator[5:].isdigit()
                            or not isinstance(count, int) or not 1 <= int(source.locator[5:]) <= count):
                        raise AppError(422, 'invalid_source', 'Document page reference is invalid.')
                if evidence.quality and evidence.quality.get('status') == 'poor':
                    raise AppError(422, 'poor_evidence', 'Evidence quality requires recapture.')
                quality.append((evidence.quality or {}).get('status', 'unknown'))
                seen.add(source.evidence_id)
            if provenance and (provenance.evidence_id not in seen or
                    provenance.page_number is not None and not any(
                        s.evidence_id == provenance.evidence_id and s.locator == f'page:{provenance.page_number}'
                        for s in body.sources)):
                raise AppError(422, 'invalid_source', 'Extraction provenance does not match its source.')
            with self.observability.span('observation.normalize',
                    {'node': 'deterministic_validation'}) as normalize_span:
                normalize_started = monotonic()
                normalized = normalize(body.raw_value, body.unit, field)
                normalize_span({'outcome': 'validation_failure' if normalized.error else 'success',
                    'validation': 'invalid' if normalized.error else 'valid',
                    'code': 'invalid' if normalized.error else None,
                    'duration_ms': (monotonic() - normalize_started) * 1000})
            revision = max((o.revision for o in history if o.field_key == field.key), default=0) + 1
            obs = Observation(id=uuid4(), field_key=field.key, raw_value=body.raw_value,
                normalized_value=normalized.value, unit=normalized.unit, raw_unit=body.unit, context=body.context,
                status='invalid' if normalized.error else 'unconfirmed', revision=revision, sources=body.sources,
                source_quality=tuple(quality), provenance=provenance)
            self.repository.save_observation(session_id, obs)
            self._recompute(session, history + [obs])
            return obs

        payload = [str(session_id), body.model_dump(mode='json')]
        if provenance:
            payload.append(provenance.model_dump(mode='json'))
        return self.tasks.once(actor, 'recordObservation', key, payload, create)

    @observed('observation.confirm')
    def confirm(self, actor: Profile, session_id: UUID, body: Confirmation, key: str) -> Session:
        self.tasks.require_worker_session(actor, session_id)

        def resolve():
            self.tasks.require_worker_session(actor, session_id)
            session = self.repository.lock_session(session_id)
            if not session or session.status in {'escalated', 'submitted', 'reviewed'}:
                raise AppError(409, 'invalid_state', 'Session cannot accept confirmations.')
            history = self.repository.observations(session_id)
            obs = next((o for o in history if o.id == body.observation_id), None)
            if not obs:
                raise AppError(404, 'not_found', 'Observation not found.')
            revision = max(o.revision for o in history if o.field_key == obs.field_key)
            if revision != body.expected_revision:
                raise AppError(409, 'revision_conflict', 'Observation revision has changed.')
            _, fields, _ = self._template(session)
            field = next(f for f in fields if f.key == obs.field_key)
            raw = body.corrected_value if body.decision == 'correct' else obs.raw_value
            reject_sensitive(raw, body.reason)
            if body.decision == 'correct' and not body.reason:
                raise AppError(422, 'reason_required', 'A correction reason is required.')
            normalized = normalize(raw, obs.raw_unit, field)
            if normalized.error:
                raise AppError(422, 'invalid_value', 'A valid observation is required.')
            if field.require_context and not all(obs.context.model_dump().values()):
                raise AppError(422, 'context_required', 'Measurement context is required.')
            replacement = obs.model_copy(update={'id': uuid4(), 'raw_value': raw,
                'normalized_value': normalized.value, 'status': 'confirmed', 'revision': revision + 1,
                'supersedes_id': obs.id, 'resolution_reason': body.reason})
            self.repository.save_observation(session_id, replacement)
            return self._recompute(session, history + [replacement])

        return self.tasks.once(actor, 'confirmObservation', key, [str(session_id), body.model_dump(mode='json')], resolve)

    def escalate(self, actor: Profile, session_id: UUID, expected_revision: int, reason: str, key: str) -> Session:
        """Explicit human request for qualified review. No professional conclusion is made."""
        self.tasks.require_worker_session(actor, session_id)
        if reason not in {'outside_authority', 'unresolved_evidence'}:
            raise AppError(422, 'invalid_reason', 'Select a supported escalation reason.')

        def request_review():
            self.tasks.require_worker_session(actor, session_id)
            session = self.repository.lock_session(session_id)
            if not session or session.status in {'escalated', 'submitted', 'reviewed'}:
                raise AppError(409, 'invalid_state', 'Session cannot be escalated.')
            if session.revision != expected_revision:
                raise AppError(409, 'revision_conflict', 'Session revision has changed.')
            _, fields, rules = self._template(session)
            snapshot = self._evaluate(fields, rules, self.repository.observations(session_id))
            issue = Issue(code=reason, field_key='workflow')
            snapshot = snapshot.model_copy(update={'issues': (*snapshot.issues, issue)})
            action = Action(type='escalate', instruction='Request qualified review.', reason=reason)
            updated = session.model_copy(update={'status': 'escalated', 'revision': session.revision + 1,
                'next_action': action, 'issues': [i.model_dump(mode='json') for i in snapshot.issues]})
            self.repository.save_session(updated)
            self.repository.save_snapshot(session_id, updated.revision, snapshot)
            return updated

        return self.tasks.once(actor, 'escalateSession', key, [str(session_id), expected_revision, reason], request_review)
