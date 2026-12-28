import copy
import pytest
from evaluation.trajectdb_poc.diagnose import diagnose, compare, metrics, validate, QUERY


def rows():
    return [{'trace_id': run, 'span_id': str(i), 'parent_span_id': str(i-1) if i else None,
             'tool_name': name, 'start_ns': i, 'attributes': {'outcome': outcome}}
            for run, outcomes in [('good', ['pass', 'pass']), ('bad', ['fail', 'fail'])]
            for i, (name, outcome) in enumerate(zip(['extract', 'validate'], outcomes))]


def test_diagnosis_and_parent_evidence_preserve_input():
    data = rows()
    before = copy.deepcopy(data)
    result = diagnose(data)
    bad = next(r for r in result if r['trace_id'] == 'bad')
    assert bad['findings'][1]['likely_preceding_cause']['span_id'] == '0'
    assert compare(data, 'good', 'bad')['first_divergence']['good_steps'] == ['0']
    assert data == before


def test_metrics_include_false_positive_and_missed_failure():
    data = rows()
    labels = [{'trace_id': 'bad', 'span_id': '0', 'failed': True},
              {'trace_id': 'bad', 'span_id': '1', 'failed': False},
              {'trace_id': 'good', 'span_id': '1', 'failed': True}]
    result = metrics(data, diagnose(data), labels)
    assert (result['tp'], result['fp'], result['fn']) == (1, 1, 1)
    assert result['precision'] == result['recall'] == .5
    assert result['unlabeled_steps'] == 1


def test_missing_steps_and_cycles():
    data = rows()
    data[2]['parent_span_id'] = '1'
    assert diagnose(data)
    data.pop()
    assert compare(data, 'good', 'bad')['differences'][-1]['kind'] == 'delete'
    with pytest.raises(ValueError):
        validate(data + [data[0]])
    with pytest.raises(ValueError):
        compare(data, 'missing', 'bad')


def test_native_query_when_enabled():
    import os
    if os.getenv('PRAMAAN_TEST_TRAJECTDB_NATIVE') != '1':
        pytest.skip('Native TrajectDB opt-in required')
    import trajectdb
    with trajectdb.open(':memory:') as db:
        db.ingest_span({'trace_id': 'a'*32, 'span_id': 'b'*16, 'name': 'extract_fail',
                        'tool_name': 'extract', 'start_ns': 1, 'attributes': {'outcome': 'fail'}})
        exported = db.query(QUERY)['rows']
        assert len(diagnose(exported)[0]['findings']) == 1
