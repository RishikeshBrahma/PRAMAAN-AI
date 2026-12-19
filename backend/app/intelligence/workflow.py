TRANSITIONS = {
    'collecting': {'processing', 'needs_evidence', 'ready_for_review', 'escalated'},
    'processing': {'collecting', 'needs_evidence', 'ready_for_review', 'escalated'},
    'needs_evidence': {'collecting', 'processing', 'ready_for_review', 'escalated'},
    'ready_for_review': {'collecting', 'needs_evidence', 'escalated'},
    'escalated': {'submitted'},
    'submitted': {'reviewed', 'rework_requested', 'escalated'},
    'rework_requested': {'needs_evidence', 'ready_for_review', 'escalated'},
    'reviewed': set(),
}


def assessed_state(*, unresolved: bool, escalate: bool) -> str:
    if escalate:
        return 'escalated'
    return 'needs_evidence' if unresolved else 'ready_for_review'


def transition(current: str, target: str, *, human_submission: bool = False, human_review: bool = False) -> str:
    if current == target:
        return current
    if target == 'submitted' and current in {'ready_for_review', 'escalated'} and human_submission:
        return target
    if current == 'submitted' and target in {'reviewed', 'rework_requested', 'escalated'} and human_review:
        return target
    if target in {'submitted', 'reviewed', 'rework_requested'} or current == 'submitted':
        raise ValueError('Explicit human action required')
    if target not in TRANSITIONS.get(current, set()):
        raise ValueError('Invalid workflow transition')
    return target
