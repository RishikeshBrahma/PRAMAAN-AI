"""Local, synthetic failure investigation using the embedded TrajectDB SDK."""
import argparse
from itertools import count
import json
from pathlib import Path
from time import time_ns

from app.intelligence.schemas import Confirmation
from . import replay

DEFAULT_OUTPUT = Path(__file__).with_name('demo_results.json')


def run_demo(emit=lambda line: None):
    import trajectdb

    history = replay.validate_case('incorrect_number')
    review = Confirmation(observation_id=history[0].id, expected_revision=1, decision='confirm')
    before = tuple(o.model_dump_json() for o in history), review.model_dump_json()
    source = history[0].sources[0].evidence_id.hex
    original_id = replay.uid('demo:original')
    alternative_id = replay.uid('demo:alternative')
    original_extract = replay.uid('demo:original:extract')
    original_validate = replay.uid('demo:original:validate')
    recorder = replay.database()
    # Synthetic timestamps keep the two-step history ordered on Windows clocks.
    timestamps = count(time_ns(), 1_000_000)

    def write(db, run, step, parent, tool, outcome, branch_of=None):
        # Reuse the Phase 6.9 allowlist before sending metadata to the DLL.
        replay.record(recorder, run_id=run, step_id=step, parent_step_id=parent,
                      tool_name=tool, outcome=outcome, latency_ms=0,
                      source_ref=source, branch_of=branch_of)
        attrs = next(s for s in replay.all_steps(recorder) if s['step_id'] == step)
        span = {'trace_id': run, 'span_id': step[:16], 'name': tool + '_' + outcome,
                'kind': 'TOOL', 'tool_name': tool, 'start_ns': next(timestamps),
                'attributes': attrs}
        if parent:
            span['parent_span_id'] = parent[:16]
        if db.ingest_span(span).get('ingested') != 1:
            raise RuntimeError('Span ingestion failed')

    def sql_rows(db, sql):
        return db.query(sql)['rows']

    def trace_history(db, trace):
        # IDs are fixed, generated hexadecimal values, never user input.
        return sql_rows(db, "SELECT trace_id, span_id, parent_span_id, name, attributes "
                        f"FROM spans WHERE trace_id = '{trace}' ORDER BY start_ns")

    def public_rows(rows):
        return [{'trace_id': r['trace_id'], 'span_id': r['span_id'],
                 'parent_span_id': r['parent_span_id'], 'name': r['name'],
                 'step_id': r['attributes']['step_id'],
                 'source_ref': r['attributes']['source_ref'],
                 'branch_of': r['attributes']['branch_of']} for r in rows]

    try:
        with trajectdb.open(':memory:') as db:
            write(db, original_id, original_extract, None, 'extract', 'fail')
            original = replay.assess(history)
            if 'fail' not in original['rule_outcomes']:
                raise RuntimeError('Expected original range validation to fail')
            write(db, original_id, original_validate, original_extract, 'validate', 'fail')
            failed = sql_rows(db, "SELECT trace_id, span_id, parent_span_id, name, attributes "
                              f"FROM spans WHERE trace_id = '{original_id}' AND name = 'extract_fail'")
            if len(failed) != 1:
                raise RuntimeError('Failed extraction was not retrieved')
            original_rows = trace_history(db, original_id)
            if len(original_rows) != 2:
                raise RuntimeError('Original history is incomplete')
            emit(f"Original failed extraction: {history[0].normalized_value} m")
            emit('SQL-retrieved original history')
            for row in original_rows:
                emit(f"  {row['name']}  span={row['span_id']}")

            # Separate trace and parent link simulate a branch in the embedded SDK.
            candidate = replay.mocked_number_candidate(history[0])
            alternative_extract = replay.uid('demo:alternative:extract')
            write(db, alternative_id, alternative_extract, original_validate, 'extract', 'pass',
                  branch_of=original_validate)
            alternative = replay.assess([candidate])
            outcome = 'fail' if 'fail' in alternative['rule_outcomes'] else (
                'unknown' if 'unknown' in alternative['rule_outcomes'] else 'pass')
            write(db, alternative_id, replay.uid('demo:alternative:validate'), alternative_extract,
                  'validate', outcome, branch_of=original_validate)
            alternative_rows = trace_history(db, alternative_id)
            original_after = trace_history(db, original_id)
            unchanged = original_rows == original_after
            evidence_unchanged = before == (tuple(o.model_dump_json() for o in history), review.model_dump_json())
            lineage_ok = (len(alternative_rows) == 2
                          and alternative_rows[0]['attributes']['branch_of'] == original_validate
                          and alternative_rows[0]['parent_span_id'] == original_validate[:16]
                          and all(r['attributes']['source_ref'] == source for r in alternative_rows))
            if not unchanged or not evidence_unchanged or not lineage_ok:
                raise RuntimeError('Isolation or evidence preservation check failed')
            emit(f"Mocked alternative: {candidate.normalized_value} m (unconfirmed)")
            emit(f"Validation: {original['rule_outcomes']} -> {alternative['rule_outcomes']}")
            emit(f"Next action: {alternative['proposed_action']}")
            emit(f'Original spans unchanged: {unchanged}; evidence and review unchanged: {evidence_unchanged}')
            return {
                'scenario': 'incorrect_number', 'mode': 'embedded_memory',
                'dll_version': db.version, 'branch_mode': 'simulated_separate_trace',
                'native_server_branch_verified': False,
                'source_ref': source, 'failed_extraction': public_rows(failed),
                'original_history': public_rows(original_rows),
                'alternative_history': public_rows(alternative_rows),
                'comparison': {'original_value_m': history[0].normalized_value,
                    'mocked_candidate_m': candidate.normalized_value, 'candidate_status': candidate.status,
                    'same_source': candidate.sources == history[0].sources,
                    'original_validation': original, 'alternative_validation': alternative},
                'preservation': {'original_spans_unchanged': unchanged,
                    'original_evidence_and_review_unchanged': evidence_unchanged,
                    'logical_lineage_verified': lineage_ok,
                    'original_review_decision': review.decision},
            }
    finally:
        recorder.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run_demo(print)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf8')
    print(f'Report written to {args.output}')


if __name__ == '__main__':
    main()
