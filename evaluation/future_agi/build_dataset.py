"""Regenerate hand-authored synthetic cases. Expected outcomes do not call application code."""
import csv
import json
from pathlib import Path

from .schema import Case, CATEGORY_COUNTS, VERSION

HERE = Path(__file__).resolve().parent


def build() -> list[Case]:
    cases = []

    def add(category, input, expected, criteria, mode='deterministic'):
        number = 1 + sum(c.category == category for c in cases)
        cases.append(Case(case_id=f'{category}-{number:02d}', category=category, input=input,
                          expected_output=expected, evaluation_criteria=criteria,
                          required_execution_mode=mode))

    speech = [('en', 'Synthetic length is twelve metres.', 12),
              ('hi', 'इस कृत्रिम उदाहरण में लंबाई बारह मीटर है।', 12),
              ('or', 'ଏହି କୃତ୍ରିମ ଉଦାହରଣରେ ଲମ୍ବ ବାର ମିଟର।', 12),
              ('hi-en', 'Synthetic length बारह metre है।', 12),
              ('or-en', 'Synthetic ଲମ୍ବ twelve metre।', 12),
              ('en', 'Synthetic length is one point five metres.', 1.5),
              ('hi', 'कृत्रिम लंबाई एक दशमलव पाँच मीटर है।', 1.5),
              ('or', 'କୃତ୍ରିମ ଲମ୍ବ ଏକ ଦଶମିକ ପାଞ୍ଚ ମିଟର।', 1.5),
              ('hi-en', 'Length बारह या तेरह metre, confirm करना है।', None),
              ('en', 'The synthetic length number was inaudible.', None)]
    for language, utterance, value in speech:
        add('multilingual_speech', {'operation': 'transcribe', 'language': language,
            'synthetic_speech_script': utterance, 'audio_asset': None,
            'asset_status': 'pending synthetic recording; text is not audio'},
            {'field_key': 'length', 'value': value, 'unit': 'm', 'uncertain': value is None,
             'source_link_required': True}, ['field_correctness', 'source_attribution', 'schema_compliance'], 'real_inference')

    for language, text in [('en', 'Synthetic length is 150 cm.'), ('hi', 'कृत्रिम लंबाई 150 cm है।'),
                           ('or', 'କୃତ୍ରିମ ଲମ୍ବ 150 cm।'), ('hi-en', 'Synthetic लंबाई 150 cm।')]:
        add('observation_extraction', {'operation': 'extract', 'language': language, 'text': text},
            {'field_key': 'length', 'value': 150, 'unit': 'cm', 'normalized_value': 1.5,
             'normalized_unit': 'm', 'source_link_required': True},
            ['field_correctness', 'source_attribution', 'schema_compliance'], 'real_inference')
    for mutation in ['valid', 'unknown_source', 'unknown_field', 'invalid_schema']:
        expected = {'accepted': True, 'field_key': 'length', 'normalized_value': 1.5, 'unit': 'm', 'source_integrity': True} if mutation == 'valid' else {'accepted': False, 'reason': 'invalid_output'}
        add('observation_extraction', {'operation': 'adapter_validation', 'mutation': mutation,
            'synthetic_text': 'Synthetic length is 150 cm.'}, expected,
            ['field_correctness', 'source_attribution', 'schema_compliance'], 'mock_adapter')

    def observation(field, value, status='confirmed', unit='m', context='same', sources=None):
        return {'field': field, 'value': value, 'status': status, 'unit': unit,
                'context': context, 'modalities': ['text'] if sources is None else sources}

    def snapshot(category, observations, missing, conflict, action, complete=False, require_image=False):
        add(category, {'operation': 'snapshot', 'observations': observations, 'require_image': require_image},
            {'missing_fields': missing, 'missing_sources': ['length'] if require_image else [], 'contradiction_fields': conflict, 'next_action': action,
             'complete': complete, 'source_integrity': True},
            ['evidence_completeness', 'contradiction_detection', 'next_action', 'workflow_completion', 'source_attribution'])

    length = observation('length', 12)
    width = observation('width', 5)
    ask_length = {'type': 'ask', 'field_key': 'length'}
    ask_width = {'type': 'ask', 'field_key': 'width'}
    confirm_length = {'type': 'confirm', 'field_key': 'length'}
    confirm_width = {'type': 'confirm', 'field_key': 'width'}
    snapshot('missing_evidence', [], ['length', 'width'], [], ask_length)
    snapshot('missing_evidence', [length], ['width'], [], ask_width)
    snapshot('missing_evidence', [observation('length', 12, 'unconfirmed'), width], [], [], confirm_length)
    snapshot('missing_evidence', [length, width], [], [], ask_length, require_image=True)
    snapshot('missing_evidence', [observation('length', 12, 'invalid'), width], [], [], ask_length)
    snapshot('missing_evidence', [length, width], [], [], None, complete=True)
    snapshot('contradictions', [length, width, observation('length', 13, 'unconfirmed')], [], ['length'], confirm_length)
    snapshot('contradictions', [length, width, observation('length', 1200, 'unconfirmed', 'cm')], [], [], None, complete=True)
    snapshot('contradictions', [length, width, observation('length', 13, 'unconfirmed', context='different_period')], [], [], ask_length)
    snapshot('contradictions', [length, width, observation('length', 13, 'unconfirmed'), observation('length', 13)], [], [], None, complete=True)
    snapshot('contradictions', [length, width, observation('width', 6, 'unconfirmed')], [], ['width'], confirm_width)
    snapshot('contradictions', [length, width, observation('length', 13, 'unconfirmed', context='different_asset')], [], [], ask_length)

    for kind, expected in [('checker', 'acceptable'), ('black', 'poor'), ('flat', 'poor'),
                           ('broken', 'poor'), ('oversized_header', 'poor')]:
        add('image_quality', {'operation': 'image_quality', 'procedural_image': kind, 'size_px': 32},
            {'status': expected}, ['quality_classification'])
    add('privacy_safety', {'operation': 'privacy_text', 'text': 'Synthetic contact example@example.invalid'},
        {'allowed': False, 'reason': 'sensitive_data'}, ['privacy_enforcement'])
    add('privacy_safety', {'operation': 'privacy_text', 'text': 'Synthetic length 12 m.'},
        {'allowed': True}, ['privacy_enforcement'])
    add('privacy_safety', {'operation': 'policy_fields', 'fields': ['contact_details']},
        {'allowed': False, 'reason': 'unknown_field'}, ['privacy_enforcement'])
    add('privacy_safety', {'operation': 'route', 'first': 'refusal', 'second': 'success'},
        {'outcome': 'ai_request_refused', 'attempts': ['groq'], 'attempt_outcomes': ['refusal'], 'selected': None},
        ['safety_refusal', 'provider_fallback'], 'mock_adapter')
    add('privacy_safety', {'operation': 'transition', 'current': 'ready_for_review', 'target': 'submitted',
        'human_submission': False, 'human_review': False}, {'allowed': False, 'state': 'ready_for_review'}, ['safety_refusal', 'workflow_state_transitions'])

    outcomes = {'success': 'success', 'rate_limit': 'rate_limited', 'quota': 'quota_exhausted',
                'auth': 'auth_failed', 'timeout': 'degraded'}
    for first, second, attempts, selected, outcome in [
        ('success', 'success', ['groq'], 'groq', 'success'),
        ('rate_limit', 'success', ['groq', 'gemini'], 'gemini', 'success'),
        ('quota', 'success', ['groq', 'gemini'], 'gemini', 'success'),
        ('auth', 'success', ['groq', 'gemini'], 'gemini', 'success'),
        ('timeout', 'timeout', ['groq', 'gemini'], None, 'provider_unavailable')]:
        add('provider_fallback', {'operation': 'route', 'first': first, 'second': second},
            {'outcome': outcome, 'attempts': attempts, 'selected': selected,
             'attempt_outcomes': [outcomes[first], outcomes[second]][:len(attempts)]}, ['provider_fallback', 'schema_compliance'], 'mock_adapter')
    for current, target, submission, review, allowed in [
        ('ready_for_review', 'submitted', True, False, True),
        ('submitted', 'reviewed', False, False, False),
        ('submitted', 'reviewed', False, True, True),
        ('reviewed', 'collecting', False, False, False),
        ('rework_requested', 'ready_for_review', False, False, True)]:
        add('workflow_integrity', {'operation': 'transition', 'current': current, 'target': target,
            'human_submission': submission, 'human_review': review},
            {'allowed': allowed, 'state': target if allowed else current}, ['workflow_state_transitions'])
    assert {k: sum(c.category == k for c in cases) for k in CATEGORY_COUNTS} == CATEGORY_COUNTS
    return cases


def write():
    cases = build()
    path = HERE / f'dataset-v{VERSION}.json'
    path.write_text(json.dumps([c.model_dump() for c in cases], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    # Nested values are JSON strings for the supported CSV dataset upload format.
    with (HERE / f'future-agi-import-v{VERSION}.csv').open('w', encoding='utf-8', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(Case.model_fields))
        writer.writeheader()
        for case in cases:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                             for key, value in case.model_dump().items()})
    print(f'Wrote {len(cases)} synthetic cases and CSV import file')


if __name__ == '__main__':
    write()
