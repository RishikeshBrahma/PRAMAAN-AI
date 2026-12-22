from evaluation.phase10_readiness import holdouts
from evaluation.future_agi.comparison import compare


def test_holdout_variants_are_distinct_and_keep_reference_labels():
    cases = holdouts()
    assert len(cases) == len({c.case_id for c in cases}) == 11
    assert all(c.case_id.startswith('holdout-') for c in cases)
    assert all(c.input['observations'] for c in cases)


def test_paired_comparison_measures_both_policies():
    result = compare(holdouts(), repeats=2)['policies']
    for policy in result.values():
        assert len(policy['cases']) == 11
        assert policy['metrics']['next_action_exact']['denominator'] == 11
        assert policy['median_ms'] >= 0
    assert result['adaptive']['metrics']['false_ready']['count'] == 0
