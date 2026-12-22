"""Paired, single-decision benchmark. Neither policy sees the reference answer."""
from statistics import median
from time import perf_counter_ns
from uuid import UUID

from app.intelligence import engine, planner
from app.intelligence.normalization import normalize
from app.intelligence.schemas import Context, FieldSpec, Observation, Source
from app.intelligence.validation import RuleSpec
from app.task_packs.simulated.rectangle import rectangle
from app.privacy import task_policy


def prepare(data):
    template = rectangle()
    fields = {f['key']: FieldSpec.model_validate(f) for f in template.fields}
    if data['require_image']:
        fields['length'] = fields['length'].model_copy(update={'source_modalities': ('image',)})
    history = []
    for i, row in enumerate(data['observations'], 1):
        field = fields[row['field']]
        normalized = normalize(row['value'], row['unit'], field)
        context = Context(asset_id='B' if row['context'] == 'different_asset' else 'A',
                          period='2' if row['context'] == 'different_period' else '1',
                          measurement_type=field.key)
        sources = tuple(Source(evidence_id=UUID(int=100*i+j), modality=m)
                        for j, m in enumerate(row['modalities']))
        history.append(Observation(id=UUID(int=i), field_key=field.key, revision=i,
            raw_value=row['value'], raw_unit=row['unit'], normalized_value=normalized.value,
            unit=normalized.unit, status=row['status'], context=context, sources=sources))
    return list(fields.values()), [RuleSpec.model_validate(r) for r in template.rules], template.actions, history


def references(history):
    return {('evidence:' + str(s.evidence_id), 'observation:' + str(o.id))
            for o in history for s in o.sources}


def adaptive(fields, rules, actions, history):
    snapshot = engine.evaluate(fields, rules, history)
    action, _ = planner.plan_snapshot(
        actions, fields, snapshot, history, permitted_modalities=task_policy(rectangle()).modalities)
    edges = {(e['source'], e['target']) for e in snapshot.graph.edges
             if e['kind'] == 'depends' and e['source'].startswith('evidence:')}
    return dict(missing_fields=[i.field_key for i in snapshot.issues if i.code == 'missing'],
                missing_sources=[i.field_key for i in snapshot.issues if i.code == 'source_required'],
                contradiction_fields=[i.field_key for i in snapshot.issues if i.code == 'contradiction'],
                next_action=action.model_dump(include={'type', 'field_key'}) if action else None,
                complete=not snapshot.issues,
                source_integrity=all(o.sources for o in history) and edges == references(history))


def checklist(fields, rules, actions, history):
    # Fixed order. Retain every source, check for a confirmed entry per required field.
    rows = {f.key: [o for o in history if o.field_key == f.key] for f in fields if f.required}
    missing = [key for key, entries in rows.items() if not entries]
    pending = next((k for k, entries in rows.items()
                    if not any(o.status == 'confirmed' for o in entries)), None)
    retained = [o for entries in rows.values() for o in entries]
    return dict(missing_fields=missing, missing_sources=[], contradiction_fields=[],
                next_action={'type': 'ask', 'field_key': pending} if pending else None,
                complete=pending is None, source_integrity=all(o.sources for o in retained)
                and references(retained) == references(history))


def compare(cases, repeats=15):
    results = {}
    policies = {'adaptive': adaptive, 'checklist': checklist}
    for key in policies:
        results[key] = {'cases': {}, 'metrics': {}}
    for case in cases:
        if case.input['operation'] != 'snapshot':
            continue
        args = prepare(case.input)
        samples = {k: [] for k in policies}
        for i in range(repeats + 1):
            for name in list(policies)[::1 if i % 2 else -1]:
                start = perf_counter_ns()
                output = policies[name](*args)
                elapsed = (perf_counter_ns() - start) / 1e6
                if i:
                    samples[name].append(elapsed)
                results[name]['cases'][case.case_id] = output
        for name in policies:
            results[name]['cases'][case.case_id]['median_ms'] = median(samples[name])
    for group in results.values():
        rows = group['cases']
        pairs = [(c, rows[c.case_id]) for c in cases if c.case_id in rows]
        metrics = group['metrics']

        def measure(key, values, test):
            hits = [c.case_id for c, row in values if test(c.expected_output, row)]
            metrics[key] = dict(count=len(hits), denominator=len(values), matching_ids=hits)

        for key in ('missing_fields', 'missing_sources', 'contradiction_fields', 'next_action', 'complete', 'source_integrity'):
            eligible = [(c, row) for c, row in pairs if key != 'source_integrity' or c.input['observations']]
            measure(key + '_exact', eligible, lambda e, a: e[key] == a[key])
            if key in ('missing_fields', 'missing_sources', 'contradiction_fields', 'complete'):
                measure(key + '_positive', [(c, a) for c, a in pairs if c.expected_output[key]],
                        lambda e, a: e[key] == a[key])
        measure('false_ready', [(c, a) for c, a in pairs if not c.expected_output['complete']],
                lambda e, a: a['complete'])
        measure('unnecessary_requests', [(c, a) for c, a in pairs
                if (a['next_action'] or {}).get('type') in ('ask', 'recapture', 'request_document')],
                lambda e, a: e['next_action'] != a['next_action'])
        group['median_ms'] = median(a['median_ms'] for a in rows.values())
        group['failures'] = {c.case_id: [k for k, v in c.expected_output.items() if row[k] != v]
                             for c, row in pairs if any(row[k] != v for k, v in c.expected_output.items())}
    return {'repeats_per_case': repeats, 'policies': results}
