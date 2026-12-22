from evaluation.phase97_demo import run_demo


def test_competition_demo():
    result = run_demo()
    assert result['mode'] == 'local_mock_processing'
    assert result['live_inference'] is False
    assert result['dossier']['versions'] == 2
    assert result['dossier']['final_outcome'] == 'reviewed'
    assert result['authority_escalation']
    assert result['blur_quality_status'] == 'poor'
    assert result['scenario_metrics']['contradiction']['fp'] == 0
