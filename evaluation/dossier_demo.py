"""Generate a synthetic dossier PDF with mock services and no hosted calls."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT)]
os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
    AI_MODE='mock', ENABLE_PAID_LLM='false', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false',
    ENABLE_LIVE_VISION='false', ENABLE_FUTURE_AGI='false')

from fastapi.testclient import TestClient
from evaluation.dossier_scenario import begin, finish
from evaluation.multimodal_readiness import fixture_app, fixture_settings


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'output/pdf/synthetic_dossier.pdf')
    args = parser.parse_args()
    with TestClient(fixture_app()) as client:
        saved = begin(client, fixture_settings())
        result = finish(client, fixture_settings(), saved, args.output)
        print(result)
