import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from evaluation.multimodal_readiness import fixture_app, fixture_settings, run_cluster
from evaluation.multimodal_scenario import Scenario
from evaluation.multimodal_scenario import wav_fixture
from app.ai.providers.failures import AdapterFailure
from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID


def test_multimodal_synthetic_workflow():
    with TestClient(fixture_app()) as client:
        scenario = Scenario(client, fixture_settings())
        saved = scenario.begin()
        scenario.resume(saved)
        metrics = scenario.metrics()
        assert metrics['extraction'] == {'correct': 4, 'total': 4}
        assert metrics['contradiction'] == {'tp': 2, 'fp': 0, 'fn': 0, 'tn': 3}
        assert metrics['mandatory']['correct'] == metrics['mandatory']['total']
        assert metrics['mock_provider_attempts'] == 3


def test_speech_failure_retains_evidence_and_allows_manual_work():
    app = fixture_app()
    stt = next(r.adapter for r in app.state.provider_router.registrations if r.scope.capability == 'stt')
    stt.failure = AdapterFailure(status=401)
    with TestClient(app) as client:
        s = Scenario(client, fixture_settings())
        order = s.call('POST', '/work-orders', 'supervisor', 'create', expected=201, json={
            'template_id': str(RECTANGLE_ID), 'site': 'Synthetic', 'priority': 'low'})
        oid = order['id']
        s.call('POST', f'/work-orders/{oid}/assign', 'supervisor', 'assign',
               json={'worker_id': str(MOCK_USERS['worker'])})
        sid = s.call('POST', f'/work-orders/{oid}/start', key='start')['id']
        base = '/sessions/' + sid
        audio = s.call('POST', base + '/evidence', key='audio', expected=202, data={'modality': 'audio', 'field_keys': 'length'},
                       files={'file': ('synthetic.wav', wav_fixture(), 'audio/wav')})['id']
        for key in ('first', 'second'):
            result = s.call('POST', base + '/speech/transcriptions/' + audio, key=key, expected=503,
                            json={'consent': True})
            assert result['code'] == 'provider_unavailable'
        assert stt.calls == 1
        assert s.call('GET', base + '/evidence/' + audio)['id'] == audio
        assert s.call('GET', base + '/observations') == []
        assert s.call('GET', base + '/next-action')['field_key'] == 'length'


@pytest.mark.skipif(not os.getenv('PRAMAAN_TEST_POSTGRES_BIN'),
                    reason='Requires an explicitly selected local PostgreSQL binary directory')
def test_multimodal_actual_application_restart():
    results = run_cluster(os.environ['PRAMAAN_TEST_POSTGRES_BIN'])
    assert results['begin']['mock_provider_attempts'] == 2
    assert results['resume']['mock_provider_attempts'] == 1
    assert results['resume']['extraction'] == {'correct': 1, 'total': 1}
