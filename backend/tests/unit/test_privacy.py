from datetime import datetime, timedelta, timezone
from uuid import UUID

import cv2
import numpy as np
import pytest

from app.ai.observability import safe_attributes
from app.ai.providers.health import Scope
from app.ai.providers.router import Registration
from app.core.config import Settings
from app.core.errors import AppError
from app.intelligence.planner import Candidate, decide
from app.intelligence.schemas import Issue
from app.privacy import (TaskPolicy, external_source, permitted_scopes, redact, reject_sensitive,
                         sanitize_image, scoped_text, task_policy, task_prompt)
from app.schemas.tasks import Action
from app.task_packs.simulated.rectangle import rectangle


@pytest.mark.parametrize('placeholder', [
    'synthetic@example.invalid', 'ABCDE1234F', '2345 6789 0123', '+91 90000 00000',
    '९०००००००००', '୯୦୦୦୦୦୦୦୦୦', '२३४५ ६७८९ ०१२३', '୨୩୪୫ ୬୭୮୯ ୦୧୨୩',
])
def test_redaction_and_rejection_do_not_echo(placeholder):
    clean, changed = redact('sample ' + placeholder)
    assert changed and placeholder not in clean and '[REDACTED:' in clean
    with pytest.raises(AppError) as error:
        reject_sensitive({'nested': [placeholder]})
    assert placeholder not in str(error.value)


def test_measurements_and_scoped_fragments():
    text = 'Synthetic asset box-42. Length is 12.5 m. Contact synthetic@example.invalid\nWidth: 2.8 m'
    assert not redact('12.5 m, 1200 cm, box-42')[1]
    assert scoped_text(text, ('length',)) == 'Length is 12.5 m'
    assert scoped_text('Unlabelled prose', ('length',)) == ''
    assert scoped_text('Length: 12 m unrelated private prose', ('length',)) == 'Length: 12 m'
    assert task_prompt('Confirm length', TaskPolicy(required=('length',)))
    assert not task_prompt('Confirm length and read the whole note', TaskPolicy(required=('length',)))


def test_multilingual_measurements_and_identifiers():
    for text in ('Length: 12.5 m', 'लंबाई: १२.५ m', 'ଲମ୍ବ: ୧୨.୫ m',
                 'Task 00000000-0000-0000-0000-000000000101'):
        assert not redact(text)[1]
    assert redact('संपर्क ९०००००००००.')[0] == 'संपर्क [REDACTED:phone].'
    assert redact('ଯୋଗାଯୋଗ synthetic@example.invalid')[1]
    assert scoped_text('लंबाई: १२.५ m', ('length',)) == 'लंबाई: १२.५ m'
    assert scoped_text('ଲମ୍ବ: ୧୨.୫ m', ('length',)) == 'ଲମ୍ବ: ୧୨.୫ m'


def test_task_policy_required_optional_conditional_and_modality():
    policy = TaskPolicy(required=('length',), optional=('note',), conditional=(('width', 'length'),),
                        modalities=('text',))
    policy.fields(['length', 'note'], 'text', set())
    with pytest.raises(AppError):
        policy.fields(['width'], 'text', set())
    policy.fields(['width'], 'text', {'length'})
    with pytest.raises(AppError):
        policy.fields(['length'], 'image')
    with pytest.raises(AppError):
        policy.fields(['other'])
    with pytest.raises(AppError):
        policy.model_copy(update={'methods': ('manual',)}).require_method('local')
    with pytest.raises(AppError):
        task_policy(rectangle().model_copy(update={'simulated': False}))


def test_provider_scope_intersection_and_legacy_source():
    from types import SimpleNamespace
    scopes = (Scope('groq', 'synthetic', 'text'), Scope('sarvam', 'synthetic', 'stt'))
    router = SimpleNamespace(registrations=tuple(Registration(s, None) for s in scopes))
    policy = TaskPolicy(required=('length',), providers=(('groq', 'text'),))
    assert permitted_scopes(router, policy, 'text', (scopes[0],)) == (scopes[0],)
    assert permitted_scopes(router, policy, 'stt') == ()
    assert permitted_scopes(router, policy, 'text', ()) == ()
    with pytest.raises(AppError):
        external_source(SimpleNamespace(quality={}), policy, 'text')
    with pytest.raises(AppError):
        external_source(SimpleNamespace(quality={'policy_fields': ['length'], 'policy_version': 'synthetic-v1'}),
                        policy, 'text')
    with pytest.raises(AppError):
        external_source(SimpleNamespace(quality={'policy_fields': ['other'], 'policy_version': policy.version}),
                        policy, 'text')


def test_image_metadata_removed_from_external_copy():
    from PIL import Image, PngImagePlugin
    from io import BytesIO
    buffer = BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text('Comment', 'synthetic-private-marker')
    Image.new('RGB', (16, 16), 'white').save(buffer, format='PNG', pnginfo=info)
    original = buffer.getvalue()
    sanitized = sanitize_image(original)
    assert b'synthetic-private-marker' in original and b'synthetic-private-marker' not in sanitized
    assert cv2.imdecode(np.frombuffer(sanitized, np.uint8), cv2.IMREAD_COLOR).shape == (16, 16, 3)
    with pytest.raises(AppError):
        sanitize_image(b'invalid')


def test_retention_is_review_only_and_respects_holds():
    policy = Settings(_env_file=None, privacy_retention_policy={'original_evidence_days': 10}).privacy_retention_policy
    created = datetime(2026, 1, 1, tzinfo=timezone.utc)
    now = created + timedelta(days=11)
    assert policy.review_due('original_evidence', created, now, hold=False, referenced=False)
    assert not policy.review_due('original_evidence', created, now, hold=True, referenced=False)
    assert not policy.review_due('original_evidence', created, now, hold=False, referenced=True)
    with pytest.raises(ValueError):
        policy.review_due('audit', created.replace(tzinfo=None), now, hold=False, referenced=False)


def test_trace_allowlist_drops_payloads():
    assert safe_attributes({'prompt': 'synthetic@example.invalid', 'provider': 'groq',
                            'reason': 'synthetic@example.invalid', 'duration_ms': 12}) == {
                                'provider': 'groq', 'duration_ms': 12}


def test_planner_does_not_request_completed_or_unrelated_fields():
    candidate = Candidate(id='ask', action=Action(type='ask', field_key='length', instruction='Collect', reason='test'))
    action, trace = decide([candidate], {'length'}, [Issue(code='rule_fail', field_key='length')], role='worker', attempts={})
    assert action.type == 'escalate' and not trace.entries[0].eligible
