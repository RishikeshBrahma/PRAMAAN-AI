import json
import os

import pytest

from evaluation.trajectdb_poc import demo, replay


def test_mocked_candidate_preserves_source_and_original():
    original = replay.validate_case('incorrect_number')[0]
    before = original.model_dump_json()
    candidate = replay.mocked_number_candidate(original)
    assert original.model_dump_json() == before
    assert candidate.sources == original.sources
    assert candidate.supersedes_id == original.id
    assert candidate.status == 'unconfirmed'
    assert replay.assess([original])['rule_outcomes'] == ['fail']
    assert replay.assess([candidate])['rule_outcomes'] == ['unknown']


@pytest.mark.skipif(os.environ.get('PRAMAAN_TEST_TRAJECTDB_NATIVE') != '1',
                    reason='Local DLL test requires explicit opt-in')
def test_demo_sql_history_and_isolation():
    lines = []
    report = demo.run_demo(lines.append)
    assert [s['name'] for s in report['original_history']] == ['extract_fail', 'validate_fail']
    assert report['failed_extraction'][0]['span_id'] == report['original_history'][0]['span_id']
    assert [s['name'] for s in report['alternative_history']] == ['extract_pass', 'validate_unknown']
    assert report['original_history'][0]['trace_id'] != report['alternative_history'][0]['trace_id']
    assert all(report['preservation'][key] for key in (
        'original_spans_unchanged', 'original_evidence_and_review_unchanged', 'logical_lineage_verified'))
    assert report['comparison']['same_source']
    assert report['comparison']['alternative_validation']['proposed_action'] == 'confirm'
    assert not report['native_server_branch_verified']
    serialized = json.dumps(report)
    assert 'C:\\' not in serialized
    assert 'attributes' not in serialized
    assert lines.index('SQL-retrieved original history') < next(
        i for i, line in enumerate(lines) if line.startswith('Mocked alternative:'))
