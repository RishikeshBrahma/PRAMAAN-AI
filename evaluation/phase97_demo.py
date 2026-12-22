"""Repeatable local competition scenario using the actual API and mock adapters."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter

if __name__ == '__main__':
    os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
        AI_MODE='mock', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false',
        ENABLE_LIVE_VISION='false', ENABLE_PAID_LLM='false', ENABLE_FUTURE_AGI='false')

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.repositories.mock import MOCK_USERS
from app.task_packs.simulated.rectangle import RECTANGLE_ID
from evaluation.dossier_scenario import finish
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario, image_fixture


def run_demo():
    started = perf_counter()
    with TestClient(fixture_app()) as client:
        settings = fixture_settings()
        scenario = Scenario(client, settings)
        saved = scenario.begin()
        base = '/sessions/' + saved['session']
        # A deliberately blurred synthetic image exercises quality assessment.
        image = cv2.imdecode(np.frombuffer(image_fixture(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        blurred = cv2.imencode('.png', cv2.GaussianBlur(image, (51, 51), 20))[1].tobytes()
        photo = scenario.call('POST', base + '/evidence', key='demo-blur', expected=202,
            data={'modality': 'image', 'field_keys': 'length', 'purpose': 'human_correction'},
            files={'file': ('synthetic.png', blurred, 'image/png')})
        quality = scenario.call('GET', base + '/images/' + photo['id'] + '/quality')
        scenario.resume(saved)
        observations = scenario.call('GET', base + '/observations')
        latest = max((o for o in observations if o['field_key'] == 'length'), key=lambda o: o['revision'])
        scenario.call('POST', base + '/confirmations', key='demo-latest-confirm', json={
            'observation_id': latest['id'], 'expected_revision': latest['revision'], 'decision': 'confirm'})
        preview = scenario.call('GET', base + '/reports/preview')
        assert preview['complete']
        report = scenario.call('POST', base + '/submit', key='demo-submit', expected=201,
            json={'expected_revision': preview['session']['revision'], 'allow_unresolved': False})
        result = finish(client, settings, dict(session=saved['session'], report=report['id'],
            evidence=saved['document']))
        # Separate unresolved assignment demonstrates the authority boundary.
        order = scenario.call('POST', '/work-orders', 'supervisor', 'authority-order', expected=201,
            json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic authority check', 'priority': 'low'})
        scenario.call('POST', f"/work-orders/{order['id']}/assign", 'supervisor', 'authority-assign',
            json={'worker_id': str(MOCK_USERS['worker'])})
        session = scenario.call('POST', f"/work-orders/{order['id']}/start", key='authority-start')
        escalated = scenario.call('POST', '/sessions/' + session['id'] + '/workflow', key='authority-escalate',
            json={'kind': 'escalate', 'expected_revision': session['revision'], 'reason': 'outside_authority'})
        assert escalated['session']['status'] == 'escalated'
        return {'mode': 'local_mock_processing', 'live_inference': False, 'dossier': result,
            'authority_escalation': True, 'blur_quality_status': quality.get('status'),
            'scenario_metrics': scenario.metrics(), 'elapsed_ms': round((perf_counter()-started)*1000, 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = run_demo()
    if args.output:
        with args.output.open('x', encoding='utf8') as f:
            json.dump(result, f, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != 'scenario_metrics'}, indent=2))


if __name__ == '__main__':
    main()
