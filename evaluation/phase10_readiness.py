"""Offline competition readiness evaluation. No live provider or hosted mode."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path

if __name__ == '__main__':
    from evaluation import offline_guard  # Restrict Python network access before app imports.
    os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
        AI_MODE='mock', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false',
        ENABLE_LIVE_VISION='false', ENABLE_PAID_LLM='false', ENABLE_FUTURE_AGI='false')

from evaluation.future_agi.comparison import compare
from evaluation.future_agi.runner import load_cases, run
from evaluation.phase97_demo import run_demo

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.0.0'


def holdouts():
    """Unseen numeric variants; preserve relationships and original reference labels."""
    cases = []
    for original in load_cases():
        data = original.input
        if data.get('operation') != 'snapshot' or not data['observations']:
            continue
        case = original.model_copy(deep=True)
        case.case_id = 'holdout-' + original.case_id
        for row in case.input['observations']:
            row['value'] = row['value'] * 7
        cases.append(case)
    return cases


def evaluate():
    historical = [run(c) for c in load_cases()]
    cases = holdouts()
    comparison = compare(cases)
    speech = json.loads((ROOT / 'evaluation/future_agi/results/phase6861-analysis-v1.json').read_text())
    return {
        'evaluation_version': VERSION,
        'execution': 'offline_deterministic_and_mock',
        'external_requests': 0,
        'historical_fixture_rerun': {
            'counts': dict(Counter(r.status for r in historical)),
            'results': [r.model_dump(mode='json') for r in historical],
        },
        'holdout_definition': 'Existing snapshot scenarios with numeric values scaled by 7; labels preserved.',
        'holdout_cases': [c.model_dump(mode='json') for c in cases],
        'adaptive_vs_static': comparison,
        'local_api_demo': run_demo(),
        'historical_speech_receipt': {
            'path': 'evaluation/future_agi/results/phase6861-analysis-v1.json',
            'aggregate': speech['aggregate'], 'per_language': speech['per_language'],
            'new_inference': False,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True, help='New receipt path; never overwritten')
    args = parser.parse_args()
    result = evaluate()
    with args.output.open('x', encoding='utf8') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    print(json.dumps(result['historical_fixture_rerun']['counts']))
    print('Holdout cases:', len(result['holdout_cases']))


if __name__ == '__main__':
    main()
