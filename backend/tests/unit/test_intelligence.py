import math
from uuid import UUID

import cv2
import numpy as np
import pytest

from app.intelligence import confidence, contradiction, engine, planner, quality, workflow
from app.intelligence.graph import EvidenceGraph
from app.intelligence.normalization import normalize
from app.intelligence.schemas import Context, FieldSpec, Issue, Observation, Source
from app.intelligence.validation import RuleSpec, validate
from app.schemas.tasks import Action

FIELD = FieldSpec(key='length', kind='number', unit='m', require_context=True, tolerance=0.01)
CTX = Context(asset_id='synthetic-box', measurement_type='length', period='test-period')


def observation(n, value, *, status='confirmed', context=CTX, field='length', unit='m'):
    return Observation(id=UUID(int=n), field_key=field, raw_value=value, normalized_value=value,
                       unit=unit, raw_unit=unit, status=status, revision=n,
                       sources=(Source(evidence_id=UUID(int=100+n), modality='text'),),
                       context=context, source_quality=('acceptable',))


def test_quality_measures_images_and_does_not_invent_audio_signals():
    image = np.zeros((32, 32), dtype=np.uint8)
    image[::2, ::2] = 255
    ok, data = cv2.imencode('.png', image)
    assert ok and quality.assess(data.tobytes(), 'image', max_bytes=100000).status == 'acceptable'
    for extension in ('.jpg', '.webp'):
        ok, encoded = cv2.imencode(extension, image)
        assert ok and quality.image_dimensions(encoded.tobytes()) == (32, 32)
    oversized = b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + (100000).to_bytes(4, 'big') * 2
    assert quality.assess(oversized, 'image', max_bytes=100).status == 'poor'
    _, blank = cv2.imencode('.png', np.zeros_like(image))
    assert quality.assess(blank.tobytes(), 'image', max_bytes=100000).status == 'poor'
    assert quality.assess(b'broken', 'image', max_bytes=100).status == 'poor'
    assert quality.assess(b'audio', 'audio', max_bytes=100).status == 'unknown'
    assert quality.assess(b'long', 'text', max_bytes=2).status == 'poor'
    assert quality.assess(b'\xff', 'text', max_bytes=100).status == 'poor'


def test_normalization_units_types_and_context():
    assert normalize(150, 'cm', FIELD).value == pytest.approx(1.5)
    assert normalize(1.5, 'm', FIELD).unit == 'm'
    assert normalize(1, 'kg', FIELD).error == 'incompatible_unit'
    assert normalize(1, 'm ** 999999', FIELD).error == 'unsupported_unit'
    assert normalize(True, 'm', FIELD).error == 'invalid_number'
    assert normalize(math.inf, 'm', FIELD).error == 'invalid_number'
    assert normalize('  sample   note ', None, FieldSpec(key='note')).value == 'sample note'


def test_graph_cycles_and_invalidation():
    g = EvidenceGraph()
    for name in ('source', 'field', 'rule'):
        g.node(name, 'test')
    g.depends('source', 'field')
    g.depends('field', 'rule')
    g.link('rule', 'source', 'conflicts')
    assert g.invalidate('source') == {'field', 'rule'}
    with pytest.raises(ValueError, match='cycle'):
        g.depends('rule', 'source')
    assert len(g.export().edges) == 3
    with pytest.raises(ValueError, match='Cyclic'):
        engine.validate_fields([FieldSpec(key='a', prerequisites=('b',)), FieldSpec(key='b', prerequisites=('a',))])
    with pytest.raises(ValueError, match='prerequisites'):
        engine.validate_fields([FieldSpec(key='a', prerequisites=('missing',))])


def test_conflicts_require_matching_context():
    a = observation(1, 1.5)
    assert not contradiction.detect(FIELD, [a, observation(2, 1.505)])
    assert contradiction.detect(FIELD, [a, observation(2, 2)])[0].code == 'contradiction'
    other = observation(3, 2, context=CTX.model_copy(update={'period': 'other'}))
    assert contradiction.detect(FIELD, [a, other])[0].code == 'context_clarification'
    missing = observation(4, 2, context=Context())
    assert contradiction.detect(FIELD, [missing])[0].code == 'context_clarification'


def test_registered_rules_unknown_failure_and_area():
    width = FieldSpec(key='width', kind='number', unit='m', require_context=True)
    fields = {'length': FIELD, 'width': width}
    a = observation(1, 20)
    b = observation(2, 15, field='width', context=CTX.model_copy(update={'measurement_type': 'width'}))
    rule = RuleSpec(id='rectangle_area', inputs=('length', 'width'))
    assert validate(rule, {'length': a}, fields).outcome == 'unknown'
    assert validate(rule, {'length': a, 'width': b}, fields).value == 300
    assert validate(RuleSpec(id='range', inputs=('length',), maximum=10), {'length': a}, fields).outcome == 'fail'
    assert validate(RuleSpec(id='required', inputs=('length',)), {}, fields).outcome == 'unknown'
    assert validate(RuleSpec(id='tolerance', inputs=('length', 'width'), tolerance=1), {'length': a, 'width': b}, fields).outcome == 'fail'
    source_field = FIELD.model_copy(update={'source_modalities': ('image',)})
    assert validate(RuleSpec(id='source', inputs=('length',)), {'length': a}, {'length': source_field}).outcome == 'fail'
    with pytest.raises(ValueError):
        RuleSpec(id='arbitrary_expression', inputs=('length',))


def test_confidence_uses_observed_signals():
    assert confidence.assess([], []).level == 'unknown'
    assert confidence.assess([observation(1, 1, status='unconfirmed')], []).level == 'low'
    assert confidence.assess([observation(1, 1)], []).level == 'medium'
    assert confidence.assess([observation(1, 1), observation(2, 1, status='unconfirmed')], []).level == 'high'
    assert confidence.assess([observation(1, 1), observation(2, 2, status='unconfirmed')], []).level == 'medium'
    assert confidence.assess([observation(1, 1)], [Issue(code='contradiction', field_key='length')]).level == 'low'


def test_planner_filters_authority_prerequisites_retries_then_ranks():
    action = Action(type='ask', instruction='Synthetic', field_key='length', reason='Test')
    issue = Issue(code='missing', field_key='length')
    a = planner.Candidate(id='a', action=action, prerequisites=('width',), cost=0.05)
    b = planner.Candidate(id='b', action=action, role='expert')
    c = planner.Candidate(id='c', action=action, cost=0.5)
    assert planner.plan([a, b, c], set(), [issue], role='worker', attempts={}) == action
    assert planner.plan([a, b, c], set(), [issue], role='worker', attempts={'c': 2}).type == 'escalate'
    assert planner.plan([a, c], {'width'}, [issue], role='worker', attempts={'c': 2}) == action
    assert planner.plan([], set(), [], role='worker', attempts={}) is None
    action, trace = planner.decide([a, b, c], set(), [issue], role='worker', attempts={})
    assert action == c.action and trace.selected_id == 'c'
    assert [entry.reason for entry in trace.entries] == ['prerequisite', 'authority', 'eligible']
    history = [observation(1, 20), observation(2, 18, status='unconfirmed'),
               observation(3, 17, status='unconfirmed')]
    assert planner.failed_collections(FIELD, history) == 2


def test_workflow_requires_human_submission():
    assert workflow.assessed_state(unresolved=True, escalate=False) == 'needs_evidence'
    assert workflow.assessed_state(unresolved=False, escalate=False) == 'ready_for_review'
    assert workflow.transition('collecting', 'needs_evidence') == 'needs_evidence'
    with pytest.raises(ValueError):
        workflow.transition('ready_for_review', 'submitted')
    assert workflow.transition('ready_for_review', 'submitted', human_submission=True) == 'submitted'
    with pytest.raises(ValueError):
        workflow.transition('escalated', 'collecting')


def test_engine_conflict_blocks_derivation_and_resolution_recomputes():
    width = FieldSpec(key='width', kind='number', unit='m', require_context=True)
    fields = [FIELD, width]
    rules = [RuleSpec(id='rectangle_area', inputs=('length', 'width'))]
    a, b = observation(1, 20), observation(2, 15, field='width', context=CTX.model_copy(update={'measurement_type': 'width'}))
    conflict = observation(3, 18, status='unconfirmed')
    before = engine.evaluate(fields, rules, [a, b, conflict])
    assert before.rules[0].outcome == 'unknown'
    assert any(i.code == 'contradiction' for i in before.issues)
    resolved = observation(4, 18)
    after = engine.evaluate(fields, rules, [a, b, conflict, resolved])
    assert after.rules[0].value == 270 and not after.issues
    assert len([n for n in after.graph.nodes if n['kind'] == 'observation']) == 4
