import os

import pytest

from evaluation.multimodal_readiness import run_cluster


@pytest.mark.skipif(not os.getenv('PRAMAAN_TEST_POSTGRES_BIN'), reason='Requires local PostgreSQL binaries')
def test_dossier_restart_rework_and_review():
    result = run_cluster(os.environ['PRAMAAN_TEST_POSTGRES_BIN'], dossiers=True)
    assert result['begin']['submitted']
    assert result['resume']['versions'] == 2
    assert result['resume']['final_outcome'] == 'reviewed'
