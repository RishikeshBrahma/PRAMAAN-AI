"""Local synthetic replay. SQLite is the dependency-free reference recorder."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import sqlite3
from time import perf_counter_ns
from uuid import UUID

from app.intelligence import engine, planner
from app.intelligence.schemas import Confirmation, FieldSpec, Observation, Source
from app.intelligence.normalization import normalize
from app.intelligence.validation import RuleSpec

CASES = ('conflicting_measurements', 'missing_evidence', 'incorrect_number',
         'unreadable_evidence', 'incorrect_next_action')
FIELD = FieldSpec(key='width', kind='number', unit='m', source_modalities=('image',))
RULE = RuleSpec(id='range', inputs=('width',), minimum=0, maximum=20)
ACTIONS = [
    {'type': 'ask', 'field_key': 'width', 'instruction': 'Provide a clear image.',
     'reason': 'Required source', 'planning': {'issue_codes': ['missing', 'source_required', 'invalid']}},
    {'type': 'confirm', 'field_key': 'width', 'instruction': 'Confirm the measurement.',
     'reason': 'Unresolved value', 'planning': {'issue_codes': ['unconfirmed', 'contradiction']}},
]


def uid(label):
    return hashlib.sha256(label.encode()).hexdigest()[:32]


def observation(case, value, revision, modality='image', status='unconfirmed'):
    normalized = normalize(value, 'm', FIELD)
    return Observation(id=UUID(uid(f'{case}:obs:{revision}')), field_key='width',
        raw_value=value, normalized_value=normalized.value, unit=normalized.unit, raw_unit='m', revision=revision,
        status='invalid' if normalized.error else status,
        sources=(Source(evidence_id=UUID(uid(f'{case}:source:{revision}')), modality=modality,
                        locator='region:synthetic-width'),))


def validate_case(case):
    if case == 'conflicting_measurements':
        history = [observation(case, 2.8, 1), observation(case, 3.1, 2)]
    elif case == 'missing_evidence':
        history = []
    elif case == 'incorrect_number':
        history = [observation(case, 28, 1, status='confirmed')]
    elif case == 'unreadable_evidence':
        history = [observation(case, None, 1, status='invalid')]
    else:
        history = [observation(case, 2.8, 1, modality='text', status='confirmed')]
    return history


def assess(history):
    snap = engine.evaluate([FIELD], [RULE], history)
    action, _ = planner.plan_snapshot(ACTIONS, [FIELD], snap, history, permitted_modalities=('image', 'text'))
    return {'issues': sorted({i.code for i in snap.issues}),
            'rule_outcomes': [r.outcome for r in snap.rules],
            'canonical': bool(snap.canonical), 'proposed_action': action.type if action else 'review'}


def mocked_number_candidate(original):
    """Create an unconfirmed alternative using the original synthetic source."""
    return original.model_copy(update={'id': UUID(uid('incorrect_number:candidate')),
        'raw_value': 2.8, 'normalized_value': normalize(2.8, 'm', FIELD).value,
        'status': 'unconfirmed', 'revision': 2, 'supersedes_id': original.id})


def database():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE steps (run_id TEXT, step_id TEXT PRIMARY KEY, parent_step_id TEXT, '
               'tool_name TEXT, outcome TEXT, latency_ms REAL, source_ref TEXT, branch_of TEXT)')
    return db


def record(db, *, run_id, step_id, parent_step_id, tool_name, outcome, latency_ms, source_ref, branch_of=None):
    # Only generated identifiers and fixed vocabulary cross the recorder boundary.
    if tool_name not in {'extract', 'validate', 'plan'} or outcome not in {'pass', 'fail', 'unknown'}:
        raise ValueError('Unapproved metadata')
    for value in (run_id, step_id, parent_step_id, source_ref, branch_of):
        if value is not None and (len(value) != 32 or any(c not in '0123456789abcdef' for c in value)):
            raise ValueError('Expected synthetic identifier')
    if not 0 <= latency_ms < 1e9:
        raise ValueError('Invalid latency')
    db.execute('INSERT INTO steps VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
               (run_id, step_id, parent_step_id, tool_name, outcome, latency_ms, source_ref, branch_of))


def rows(db):
    cursor = db.execute("SELECT run_id, step_id, parent_step_id, tool_name, outcome, latency_ms, source_ref, branch_of FROM steps WHERE outcome = 'fail' ORDER BY run_id, step_id")
    return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor]


def all_steps(db):
    cursor = db.execute('SELECT run_id, step_id, parent_step_id, tool_name, outcome, latency_ms, source_ref, branch_of FROM steps ORDER BY run_id, step_id')
    return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor]


def run_local():
    db = database()
    results = []
    try:
        for case in CASES:
            history = validate_case(case)
            before = [o.model_dump_json() for o in history]
            # A pre-existing synthetic human decision is part of the original record.
            reviews = (Confirmation(observation_id=history[0].id, expected_revision=1,
                       decision='confirm'),) if case == 'incorrect_number' else ()
            review_before = tuple(r.model_dump_json() for r in reviews)
            start = perf_counter_ns()
            original = assess(history)
            if case == 'incorrect_next_action':
                # Simulated planner selected submit despite the missing image.
                original['proposed_action'] = 'submit'
            elapsed = (perf_counter_ns() - start) / 1e6
            run_id, step = uid(case + ':original'), uid(case + ':validate')
            extraction_step = uid(case + ':extract')
            source_ref = history[0].sources[0].evidence_id.hex if history else None
            record(db, run_id=run_id, step_id=extraction_step, parent_step_id=None,
                   tool_name='extract', outcome=('fail' if case in {'incorrect_number',
                       'unreadable_evidence', 'missing_evidence'} else 'pass'),
                   latency_ms=0, source_ref=source_ref)
            record(db, run_id=run_id, step_id=step, parent_step_id=extraction_step,
                   tool_name='validate', outcome='fail' if original['issues'] else 'pass',
                   latency_ms=elapsed, source_ref=source_ref)
            plan_step = uid(case + ':plan')
            record(db, run_id=run_id, step_id=plan_step, parent_step_id=step,
                   tool_name='plan', outcome='fail' if case == 'incorrect_next_action' else 'pass',
                   latency_ms=0, source_ref=source_ref)
            parent = plan_step if case == 'incorrect_next_action' else step
            # Branch is a separate run referencing the failed step. No mutation of originals.
            # No branch may confirm a measurement or resolve a conflict automatically.
            branch_id = uid(case + ':branch')
            if case == 'incorrect_number':
                # A mocked re-extraction of the SAME evidence, still unconfirmed.
                candidate = mocked_number_candidate(history[0])
                alternative = [candidate]
            else:
                alternative = list(history)
            start = perf_counter_ns()
            revised = assess(alternative)
            duration = (perf_counter_ns() - start) / 1e6
            branch_extract = uid(case + ':branch:extract')
            record(db, run_id=branch_id, step_id=branch_extract, parent_step_id=parent,
                   tool_name='extract', outcome='fail' if case in {'missing_evidence', 'unreadable_evidence'}
                   else 'unknown' if case == 'conflicting_measurements' else 'pass',
                   latency_ms=0, source_ref=source_ref, branch_of=parent)
            record(db, run_id=branch_id, step_id=uid(case + ':branch:validate'),
                   parent_step_id=branch_extract, tool_name='validate',
                   outcome='fail' if revised['issues'] or 'fail' in revised['rule_outcomes'] else 'pass',
                   latency_ms=duration, source_ref=source_ref, branch_of=parent)
            record(db, run_id=branch_id, step_id=uid(case + ':branch:plan'),
                   parent_step_id=uid(case + ':branch:validate'), tool_name='plan',
                   outcome='pass', latency_ms=0, source_ref=source_ref, branch_of=parent)
            if before != [o.model_dump_json() for o in history]:
                raise RuntimeError('Original observation history changed')
            if review_before != tuple(r.model_dump_json() for r in reviews):
                raise RuntimeError('Original review decisions changed')
            if case == 'conflicting_measurements' and revised['canonical']:
                raise RuntimeError('Conflict was automatically approved')
            results.append(dict(case=case, original=original, alternative=revised,
                                original_run_id=run_id, branch_run_id=branch_id,
                                parent_step_id=parent, original_unchanged=True,
                                review_decisions_unchanged=True,
                                review_decisions=[{'observation_id': str(r.observation_id),
                                    'decision': r.decision, 'expected_revision': r.expected_revision} for r in reviews],
                                evidence_refs=[s.evidence_id.hex for o in history for s in o.sources],
                                extraction_comparison={
                                    'original_values': [o.normalized_value for o in history],
                                    'alternative_values': [o.normalized_value for o in alternative],
                                    'alternative_evidence_refs': [s.evidence_id.hex for o in alternative for s in o.sources],
                                    'alternative_statuses': [o.status for o in alternative]}))
        return {'mode': 'sqlite_reference_and_pramaan_validation', 'native_branch_verified': False,
                'scenarios': results, 'steps': all_steps(db), 'failed_steps': rows(db)}
    finally:
        db.close()


def embedded_probe():
    """Run the replay in the embedded SDK and verify stored step metadata with SQL."""
    import trajectdb
    signatures = {'open': str(inspect.signature(trajectdb.open))}
    replay = run_local()
    spans = []
    span_ids = {s['step_id']: s['step_id'][:16] for s in replay['steps']}
    if len(set(span_ids.values())) != len(span_ids):
        raise ValueError('Synthetic span ID collision')
    for step in replay['steps']:
        # Separate traces represent logical branches. No server or CoW operation is used.
        attrs = {k: v for k, v in step.items() if k not in {'run_id', 'outcome'} and v is not None}
        label = {'extract': 'extraction', 'validate': 'validation', 'plan': 'planning'}[step['tool_name']]
        suffix = {'fail': '_failed', 'pass': '_passed', 'unknown': '_unknown'}[step['outcome']]
        span = {'trace_id': step['run_id'], 'span_id': span_ids[step['step_id']],
                'name': label + suffix, 'kind': 'TOOL', 'tool_name': step['tool_name'],
                'duration_ms': step['latency_ms'], 'attributes': attrs}
        if step['parent_step_id']:
            span['parent_span_id'] = span_ids[step['parent_step_id']]
        spans.append(span)
    with trajectdb.open(':memory:') as db:
        signatures.update(ingest_spans=str(inspect.signature(db.ingest_spans)),
                          query=str(inspect.signature(db.query)))
        if hasattr(db, 'create_branch'):
            raise RuntimeError('Embedded branching capability changed; review adapter before use')
        original_spans = [s for s in spans if 'branch_of' not in s['attributes']]
        branch_spans = [s for s in spans if 'branch_of' in s['attributes']]
        selection = 'SELECT trace_id, span_id, parent_span_id, name, attributes FROM spans'
        for batch in (original_spans, branch_spans):
            ingested = db.ingest_spans(batch)
            if ingested.get('ingested') != len(batch):
                raise RuntimeError('Native ingestion count mismatch')
            if batch is original_spans:
                original_rows = db.query(selection)['rows']
        result = db.query("SELECT trace_id, span_id, parent_span_id, name, attributes FROM spans WHERE name = 'validation_failed' OR name = 'extraction_failed' OR name = 'planning_failed'")
        expected = sum(s['outcome'] == 'fail' for s in replay['steps'])
        if result.get('row_count') != expected:
            raise RuntimeError('Native SQL failed-step count mismatch')
        stored = db.query(selection)
        by_id = {r['span_id']: r for r in stored['rows']}
        if any(by_id.get(row['span_id']) != row for row in original_rows):
            raise RuntimeError('Native original spans changed after logical branching')
        if len(by_id) != len(spans):
            raise RuntimeError('Native SQL span count mismatch')
        for span in spans:
            row = by_id.get(span['span_id'], {})
            if (row.get('trace_id') != span['trace_id'] or row.get('name') != span['name']
                    or row.get('parent_span_id') != span.get('parent_span_id')
                    or row.get('attributes') != span['attributes']):
                raise RuntimeError('Native SQL span metadata mismatch')
        return {'mode': 'native_embedded_probe', 'signatures': signatures,
                'sdk_version': getattr(db, 'version', 'unknown'),
                'query_result': result, 'submitted_spans': len(spans),
                'all_metadata_verified': True, 'original_spans_unchanged': True, 'native_branch_verified': False,
                'lineage_mode': 'simulated_separate_traces', 'evaluation': replay}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--embedded-probe', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = embedded_probe() if args.embedded_probe else run_local()
    with args.output.open('x', encoding='utf8') as f:
        json.dump(result, f, indent=2)
        f.write('\n')


if __name__ == '__main__':
    main()
