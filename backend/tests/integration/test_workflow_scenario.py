import os

import pytest
from fastapi.testclient import TestClient

from evaluation.multimodal_readiness import fixture_app, fixture_settings, run_cluster
from evaluation.multimodal_scenario import Scenario
from evaluation.workflow_client import WorkflowClient


def test_workflow_multimodal_synthetic_scenario():
    with TestClient(fixture_app()) as client:
        scenario = Scenario(WorkflowClient(client), fixture_settings())
        saved = scenario.begin()
        state = scenario.resume(saved)
        metrics = scenario.metrics()
        assert state['completed'] == state['required']
        assert metrics['extraction'] == {'correct': 4, 'total': 4}
        assert metrics['contradiction'] == {'tp': 2, 'fp': 0, 'fn': 0, 'tn': 3}
        assert metrics['mandatory'] == {'correct': 5, 'total': 5}
        assert metrics['mock_provider_attempts'] == 3


@pytest.mark.skipif(not os.getenv('PRAMAAN_TEST_POSTGRES_BIN'),
                    reason='Requires explicitly selected local PostgreSQL binaries')
def test_workflow_restart_on_disposable_postgres():
    results = run_cluster(os.environ['PRAMAAN_TEST_POSTGRES_BIN'], workflow=True)
    assert results['begin']['mock_provider_attempts'] == 2
    assert results['resume']['mock_provider_attempts'] == 1
    assert results['resume']['extraction'] == {'correct': 1, 'total': 1}
