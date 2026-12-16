TRANSITIONS = {
    'collecting': {'processing', 'needs_evidence', 'ready_for_review', 'escalated'},
    'processing': {'collecting', 'needs_evidence', 'ready_for_review', 'escalated'},
    'needs_evidence': {'collecting', 'processing', 'ready_for_review', 'escalated'},
    'ready_for_review': {'collecting', 'needs_evidence', 'escalated'},
    'escalated': set(),
    'submitted': set(),
}


def assessed_state(*, unresolved: bool, escalate: bool) -> str:
    if escalate:
        return 'escalated'
    return 'needs_evidence' if unresolved else 'ready_for_review'


def transition(current: str, target: str, *, human_submission: bool = False) -> str:
    if current == target:
        return current
    if target == 'submitted' and current == 'ready_for_review' and human_submission:
        return target
    if target not in TRANSITIONS.get(current, set()):
        raise ValueError('Invalid workflow transition')
    return target
