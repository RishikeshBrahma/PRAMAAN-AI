import math

from app.intelligence.normalization import comparable
from app.intelligence.schemas import FieldSpec, Issue, Observation


def detect(field: FieldSpec, observations: list[Observation]) -> list[Issue]:
    active = [o for o in observations if o.status in {'confirmed', 'unconfirmed'} and o.normalized_value is not None]
    issues = []
    for i, left in enumerate(active):
        for right in active[i + 1:]:
            ids = (left.id, right.id)
            if not comparable(left.context, right.context, field.require_context):
                issues.append(Issue(code='context_clarification', field_key=field.key, observation_ids=ids))
                continue
            a, b = left.normalized_value, right.normalized_value
            equal = (math.isclose(a, b, rel_tol=0, abs_tol=field.tolerance)
                     if isinstance(a, (int, float)) and isinstance(b, (int, float)) else a == b)
            if not equal:
                issues.append(Issue(code='contradiction', field_key=field.key, observation_ids=ids))
    if field.require_context:
        for item in active:
            if not all(item.context.model_dump().values()):
                issues.append(Issue(code='context_clarification', field_key=field.key, observation_ids=(item.id,)))
    return issues
