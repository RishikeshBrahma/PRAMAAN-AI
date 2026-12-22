from pydantic import Field

from app.intelligence import contradiction
from app.intelligence.schemas import (FieldSpec, FrozenModel, Issue, Observation,
                                      PlanningEntry, PlanningTrace, Snapshot)
from app.schemas.tasks import Action


class Candidate(FrozenModel):
    id: str
    action: Action
    role: str = 'worker'
    prerequisites: tuple[str, ...] = ()
    issue_codes: tuple[str, ...] = ()
    order: int = 0
    weight: float = Field(default=1, ge=0, le=1)
    urgency: float = Field(default=1, ge=0, le=1)
    impact: float = Field(default=1, ge=0, le=1)
    cost: float = Field(default=1, ge=0.05, le=1)


def candidates_for(actions: list[dict], fields: list[FieldSpec]) -> list[Candidate]:
    result = []
    for index, item in enumerate(actions):
        options = {'id': str(index), 'order': index, **item.get('planning', {})}
        field = next((f for f in fields if f.key == item.get('field_key')), None)
        if field:
            options['prerequisites'] = tuple(sorted(set(options.get('prerequisites', ())) | set(field.prerequisites)))
        result.append(Candidate(action=Action.model_validate(item), **options))
    if len({c.id for c in result}) != len(result):
        raise ValueError('Duplicate action IDs')
    return result


def failed_collections(field: FieldSpec, history: list[Observation]) -> int:
    """Count failed captures since the last explicit confirmation."""
    history = sorted((o for o in history if o.field_key == field.key), key=lambda o: o.revision)
    last = max((o.revision for o in history if o.status == 'confirmed'), default=0)
    active = []
    failures = 0
    for observation in (o for o in history if o.revision >= last):
        if observation.status == 'invalid':
            failures += 1
        elif observation.status == 'unconfirmed' and contradiction.detect(field, active + [observation]):
            failures += 1
        active.append(observation)
    return failures


def decide(candidates: list[Candidate], completed: set[str], issues: list[Issue], *,
           role: str, attempts: dict[str, int], max_attempts: int = 2) -> tuple[Action | None, PlanningTrace]:
    if not issues:
        return None, PlanningTrace()
    if any(i.code in {'safety', 'authorization', 'privacy_policy', 'irrecoverable'} for i in issues):
        return Action(type='escalate', instruction='Request qualified review.',
                      reason='A mandatory review condition is present.'), PlanningTrace()
    entries = []
    permitted = []
    for candidate in candidates:
        matching = [i for i in issues if i.field_key == candidate.action.field_key and
                    (not candidate.issue_codes or i.code in candidate.issue_codes)]
        if candidate.role != role:
            reason = 'authority'
        elif not matching:
            reason = 'issue_not_applicable'
        elif candidate.action.type in {'ask', 'recapture', 'request_document'} and (
                candidate.action.field_key in completed or not any(i.code in {
                    'missing', 'invalid', 'context_clarification', 'source_required', 'contradiction',
                    'insufficient_quality'} for i in matching)):
            reason = 'issue_not_applicable'
        elif candidate.action.type == 'confirm' and any(
                i.field_key == candidate.action.field_key and i.code == 'invalid' for i in issues):
            reason = 'issue_not_applicable'
        elif not set(candidate.prerequisites) <= completed:
            reason = 'prerequisite'
        elif attempts.get(candidate.id, 0) >= max_attempts:
            reason = 'retry_limit'
        else:
            reason = 'eligible'
            permitted.append(candidate)
        score = candidate.weight * candidate.urgency * candidate.impact / (candidate.cost + 0.01) if reason == 'eligible' else None
        entries.append(PlanningEntry(action_id=candidate.id, weight=candidate.weight, urgency=candidate.urgency,
            impact=candidate.impact, cost=candidate.cost, eligible=reason == 'eligible', reason=reason, score=score))
    trace = PlanningTrace(entries=tuple(entries))
    if not permitted:
        pending = next((i for i in issues if i.code == 'unconfirmed'
                        and all(other.code == 'unconfirmed' for other in issues
                                if other.field_key == i.field_key)), None)
        if role == 'worker' and pending and any(c.role == role and c.action.field_key == pending.field_key
                and set(c.prerequisites) <= completed for c in candidates):
            return Action(type='confirm', field_key=pending.field_key, instruction='Review the recorded observation.',
                          reason='Human confirmation is required.'), trace
        return Action(type='escalate', instruction='Request qualified review.', reason='No permitted collection action remains.'), trace
    winner = min(permitted, key=lambda c: (-(c.weight * c.urgency * c.impact / (c.cost + 0.01)), c.order, c.id))
    return winner.action, trace.model_copy(update={'selected_id': winner.id})


def plan(candidates: list[Candidate], completed: set[str], issues: list[Issue], *,
         role: str, attempts: dict[str, int], max_attempts: int = 2) -> Action | None:
    return decide(candidates, completed, issues, role=role, attempts=attempts, max_attempts=max_attempts)[0]


def plan_snapshot(actions: list[dict], fields: list[FieldSpec], snapshot: Snapshot,
                  observations: list[Observation], *, permitted_modalities: tuple[str, ...] = (),
                  failed_images: dict[str, int] | None = None) -> tuple[Action | None, Snapshot]:
    candidates = candidates_for(actions, fields)
    # Older approved templates may declare an image requirement while their
    # existing ask action only lists "missing". Reuse that action's authority,
    # prerequisites and retry budget. Never invent a collection permission.
    missing_sources = {i.field_key for i in snapshot.issues if i.code == 'source_required'}
    specs = {f.key: f for f in fields}
    for index, candidate in enumerate(candidates):
        key = candidate.action.field_key
        field = specs.get(key)
        if (key in missing_sources and field and field.source_modalities == ('image',)
                and 'image' in permitted_modalities
                and all(i.code in {'source_required', 'missing', 'unconfirmed', 'invalid',
                                   'context_clarification', 'contradiction', 'rule_unknown'}
                        for i in snapshot.issues)
                and all(i.code in {'source_required', 'rule_unknown'} for i in snapshot.issues if i.field_key == key)
                and candidate.action.type == 'ask'
                and 'missing' in candidate.issue_codes and 'source_required' not in candidate.issue_codes):
            action = candidate.action.model_copy(update={
                'instruction': 'Provide a clear image supporting the recorded field.',
                'reason': 'Required image source is missing.'})
            candidates[index] = candidate.model_copy(update={
                'action': action, 'issue_codes': (*candidate.issue_codes, 'source_required')})
    attempts = {}
    for candidate in candidates:
        if candidate.action.type in {'ask', 'recapture', 'request_document'}:
            field = next((f for f in fields if f.key == candidate.action.field_key), None)
            attempts[candidate.id] = (failed_collections(field, observations)
                + (failed_images or {}).get(field.key, 0)) if field else 0
    action, trace = decide(candidates, set(snapshot.canonical), list(snapshot.issues), role='worker', attempts=attempts)
    return action, snapshot.model_copy(update={'planning': trace})
