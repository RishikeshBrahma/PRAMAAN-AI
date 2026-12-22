"""Regression coverage for image-source recovery. All data is synthetic."""
from uuid import UUID

import pytest

from app.intelligence import engine, planner
from app.intelligence.schemas import Context, FieldSpec, Issue, Observation, Source
from app.intelligence.validation import RuleSpec
from app.task_packs.simulated.rectangle import rectangle
from app.privacy import task_policy


def observation(number, value=12, modality='text', status='confirmed', field='length'):
    return Observation(id=UUID(int=number), field_key=field, raw_value=value, normalized_value=value,
        unit='m', status=status, revision=number,
        context=Context(asset_id='synthetic', measurement_type=field, period='test'),
        sources=(Source(evidence_id=UUID(int=100 + number), modality=modality),))


def setup(history, *, allowed=True, actions=None):
    template = rectangle()
    fields = [FieldSpec.model_validate(f) for f in template.fields]
    fields[0] = fields[0].model_copy(update={'source_modalities': ('image',)})
    rules = [RuleSpec.model_validate(r) for r in template.rules]
    snapshot = engine.evaluate(fields, rules, history)
    action, planned = planner.plan_snapshot(actions if actions is not None else template.actions,
        fields, snapshot, history, permitted_modalities=task_policy(template).modalities if allowed else ())
    return action, planned


def test_missing_required_image_requests_existing_authorized_action():
    history = [observation(1), observation(2, 5, field='width')]
    action, snapshot = setup(history)
    assert any(i.code == 'source_required' for i in snapshot.issues)
    assert 'length' not in snapshot.canonical
    assert (action.type, action.field_key) == ('ask', 'length')
    assert 'image' in action.instruction
    assert snapshot.planning.selected_id == 'ask_length'
    assert setup(history, allowed=False)[0].type == 'escalate'
    _, resolved = setup(history + [observation(3, modality='image')])
    assert 'length' in resolved.canonical


def test_blurred_or_unusable_image_never_satisfies_source_requirement():
    import cv2
    import numpy as np
    from app.intelligence.quality import assess

    for pixels in (np.zeros((32, 32), dtype=np.uint8), np.full((32, 32), 128, dtype=np.uint8)):
        raw = cv2.imencode('.png', pixels)[1].tobytes()
        assert assess(raw, 'image', max_bytes=100000).status == 'poor'
    checker = ((np.indices((32, 32)).sum(axis=0) % 2) * 255).astype(np.uint8)
    blurred = cv2.GaussianBlur(checker, (9, 9), 3)
    raw = cv2.imencode('.png', blurred)[1].tobytes()
    assert assess(raw, 'image', max_bytes=100000).status == 'poor'
    assert assess(b'broken', 'image', max_bytes=100000).status == 'poor'
    # The ingestion service rejects poor evidence as an observation source.
    action, snapshot = setup([observation(1), observation(2, 5, field='width')])
    assert action.type == 'ask' and 'length' not in snapshot.canonical


def test_contradictory_image_requires_confirmation():
    action, snapshot = setup([observation(1, modality='image'),
        observation(2, 13, modality='image', status='unconfirmed'), observation(3, 5, field='width')])
    assert any(i.code == 'contradiction' for i in snapshot.issues)
    assert (action.type, action.field_key) == ('confirm', 'length')
    assert 'length' not in snapshot.canonical


def test_repeated_unsuccessful_collection_escalates():
    template = rectangle()
    fields = [FieldSpec.model_validate(f) for f in template.fields]
    history = [observation(1, status='invalid', modality='image'),
               observation(2, status='invalid', modality='image')]
    snapshot = engine.evaluate(fields, [], history)
    action, trace = planner.plan_snapshot(template.actions, fields, snapshot, history,
        permitted_modalities=task_policy(template).modalities)
    assert action.type == 'escalate'
    assert any(e.reason == 'retry_limit' for e in trace.planning.entries if e.action_id == 'ask_length')


@pytest.mark.parametrize('code', ['safety', 'authorization', 'privacy_policy', 'irrecoverable'])
def test_mandatory_escalation_does_not_enable_image_recovery(code):
    template = rectangle()
    fields = [FieldSpec.model_validate(f) for f in template.fields]
    fields[0] = fields[0].model_copy(update={'source_modalities': ('image',)})
    snapshot = engine.evaluate(fields, [], [observation(1)])
    snapshot = snapshot.model_copy(update={'issues': (*snapshot.issues, Issue(code='missing', field_key='width'), Issue(code=code, field_key='length'))})
    action, _ = planner.plan_snapshot(template.actions, fields, snapshot, [],
        permitted_modalities=task_policy(template).modalities)
    assert action.type == 'escalate'


def test_recovery_preserves_role_and_prerequisites():
    history = [observation(1)]
    actions = rectangle().actions
    actions[0]['planning']['role'] = 'expert'
    assert setup(history, actions=actions)[0].type == 'escalate'
    actions = rectangle().actions
    actions[0]['planning']['prerequisites'] = ['width']
    assert setup(history, actions=actions)[0].type == 'escalate'

