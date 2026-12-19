from uuid import UUID

import pytest

from app.orchestration.graph import WorkflowService
from app.schemas.tasks import Action, Session


@pytest.mark.parametrize(('status', 'issues', 'action', 'expected'), [
    ('needs_evidence', [{'code': 'missing'}], 'ask', 'awaiting_evidence'),
    ('needs_evidence', [{'code': 'invalid'}], 'recapture', 'recapture'),
    ('needs_evidence', [{'code': 'unconfirmed'}], 'confirm', 'awaiting_confirmation'),
    ('needs_evidence', [{'code': 'contradiction'}], 'confirm', 'conflict'),
    ('escalated', [{'code': 'contradiction'}], 'escalate', 'escalated'),
    ('ready_for_review', [], None, 'ready_for_review'),
])
def test_outcomes_follow_persisted_session(status, issues, action, expected):
    session = Session(id=UUID(int=1), order_id=UUID(int=2), status=status, revision=1,
        completed=0, required=1, issues=issues,
        next_action=Action(type=action, instruction='Synthetic instruction', reason='Synthetic reason')
        if action else None)
    assert WorkflowService._outcome({'session': session}) == expected
