import networkx as nx
from collections.abc import Callable

from app.intelligence import confidence, contradiction, validation
from app.intelligence.graph import EvidenceGraph
from app.intelligence.schemas import Assessment, FieldSpec, Issue, Observation, RuleResult, Snapshot
from app.intelligence.validation import RuleSpec
from app.intelligence.schemas import FieldSpec


def validate_fields(fields: list[FieldSpec]) -> None:
    keys = {field.key for field in fields}
    if len(keys) != len(fields) or any(p not in keys for f in fields for p in f.prerequisites):
        raise ValueError('Invalid field prerequisites')
    graph = nx.DiGraph()
    graph.add_nodes_from(keys)
    graph.add_edges_from((p, f.key) for f in fields for p in f.prerequisites)
    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError('Cyclic field prerequisites')


def evaluate(fields: list[FieldSpec], rules: list[RuleSpec], observations: list[Observation], *,
             validate_rule: Callable[[RuleSpec, dict[str, Observation], dict[str, FieldSpec]], RuleResult] | None = None,
             detect_contradictions: Callable[[FieldSpec, list[Observation]], list[Issue]] | None = None) -> Snapshot:
    """Rebuild a deterministic view from immutable revisions."""
    validate_rule = validate_rule or validation.validate
    detect_contradictions = detect_contradictions or contradiction.detect
    graph = EvidenceGraph()
    validate_fields(fields)
    specs = {f.key: f for f in fields}
    if len(specs) != len(fields) or any(k not in specs for r in rules for k in r.inputs):
        raise ValueError('Invalid template fields or rule inputs')
    for obs in observations:
        key = 'observation:' + str(obs.id)
        graph.node(key, 'observation', field_key=obs.field_key, revision=obs.revision, status=obs.status)
        for source in obs.sources:
            source_key = 'evidence:' + str(source.evidence_id)
            graph.node(source_key, 'evidence', modality=source.modality)
            graph.depends(source_key, key)
    for obs in observations:
        if obs.supersedes_id and 'observation:' + str(obs.supersedes_id) in graph.dependencies:
            graph.link('observation:' + str(obs.supersedes_id), 'observation:' + str(obs.id), 'superseded_by')
    canonical = {}
    issues = []
    assessments: dict[str, Assessment] = {}
    for field in fields:
        history = sorted((o for o in observations if o.field_key == field.key), key=lambda o: o.revision)
        # An explicit confirmation resolves earlier alternatives while preserving their history.
        last_confirmed = max((o.revision for o in history if o.status == 'confirmed'), default=0)
        active = [o for o in history if o.revision >= last_confirmed and o.status != 'superseded']
        field_issues = detect_contradictions(field, active)
        confirmed = [o for o in active if o.status == 'confirmed']
        if any(o.status == 'invalid' for o in active):
            field_issues.append(Issue(code='invalid', field_key=field.key))
        if confirmed and not set(field.source_modalities) <= {s.modality for s in confirmed[-1].sources}:
            field_issues.append(Issue(code='source_required', field_key=field.key))
        if not confirmed and field.required:
            field_issues.append(Issue(code='unconfirmed' if active else 'missing', field_key=field.key))
        if confirmed and not field_issues:
            selected = confirmed[-1]
            canonical[field.key] = selected
            name = 'field:' + field.key
            graph.node(name, 'canonical', field_key=field.key)
            graph.depends('observation:' + str(selected.id), name)
        for issue in field_issues:
            if issue.code == 'contradiction':
                a, b = issue.observation_ids
                graph.link('observation:' + str(a), 'observation:' + str(b), 'conflicts')
        issues.extend(field_issues)
        assessments[field.key] = confidence.assess(active, field_issues)
    results = []
    for index, rule in enumerate(rules):
        result = validate_rule(rule, canonical, specs)
        results.append(result)
        key = f'rule:{index}:{rule.id}:v{rule.version}'
        graph.node(key, 'rule', outcome=result.outcome)
        for field in rule.inputs:
            if field in canonical:
                graph.depends('field:' + field, key)
        if result.outcome == 'pass' and result.value is not None:
            derived = 'derived:' + key
            graph.node(derived, 'derived', value=result.value, rule_id=rule.id)
            graph.depends(key, derived)
        if result.outcome != 'pass':
            for field in rule.inputs:
                issues.append(Issue(code='rule_' + result.outcome, field_key=field))
    return Snapshot(graph=graph.export(), rules=tuple(results), issues=tuple(issues),
                    confidence=assessments, canonical={k: o.id for k, o in canonical.items()})

