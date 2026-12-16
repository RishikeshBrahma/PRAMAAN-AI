"""Invented geometry for testing only. No organizer requirements are represented."""
from uuid import UUID

from app.schemas.tasks import Template

RECTANGLE_ID = UUID(int=101)


def rectangle() -> Template:
    fields = [
        {'key': key, 'kind': 'number', 'unit': 'm', 'required': True,
         'require_context': True, 'tolerance': 0.01,
         'prerequisites': ['length'] if key == 'width' else []}
        for key in ('length', 'width')
    ]
    actions = []
    for key in ('length', 'width'):
        actions.extend([
            {'type': 'ask', 'field_key': key, 'instruction': f'Provide the synthetic {key}.',
             'reason': 'Required synthetic measurement',
             'planning': {'id': f'ask_{key}', 'issue_codes': ['missing', 'invalid', 'context_clarification']}},
            {'type': 'confirm', 'field_key': key, 'instruction': f'Confirm the synthetic {key}.',
             'reason': 'Candidate requires confirmation',
             'planning': {'id': f'confirm_{key}', 'issue_codes': ['unconfirmed', 'contradiction']}},
        ])
    return Template(id=RECTANGLE_ID, version=1, name='Synthetic rectangle evaluation', simulated=True,
                    fields=fields, rules=[{'id': 'rectangle_area', 'inputs': ['length', 'width']}],
                    actions=actions)
