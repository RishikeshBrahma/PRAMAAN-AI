"""Compare direct Phase 6.6 API calls with Phase 7 events on identical synthetic fixtures."""
import argparse
import json
import os
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT)]
if __name__ == '__main__':
    os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
        AI_MODE='mock', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false', ENABLE_LIVE_VISION='false',
        ENABLE_PAID_LLM='false', ENABLE_FUTURE_AGI='false')

from fastapi.testclient import TestClient
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario
from evaluation.workflow_client import WorkflowClient


def compare(runs):
    results = {}
    for mode in ('direct', 'workflow'):
        samples = []
        for _ in range(runs):
            app = fixture_app()
            with TestClient(app) as client:
                scenario = Scenario(WorkflowClient(client) if mode == 'workflow' else client, fixture_settings())
                started = time.perf_counter()
                saved = scenario.begin()
                state = scenario.resume(saved)
                elapsed = (time.perf_counter() - started) * 1000
                metrics = scenario.metrics()
                metrics.pop('checks')
                metrics['completed'] = state['completed'] == state['required']
                metrics['elapsed_ms'] = round(elapsed, 2)
                samples.append(metrics)
        results[mode] = {'runs': samples, 'median_elapsed_ms': round(statistics.median(
            s['elapsed_ms'] for s in samples), 2)}
    graph = fixture_app().state.workflow_service.graph.get_graph()
    results['graph'] = {'nodes_including_terminals': len(graph.nodes), 'edges': len(graph.edges)}
    results['scope'] = 'Synthetic scripted adapters and in-memory repositories; no real AI accuracy or network latency.'
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', type=int, default=5, choices=range(1, 21))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = compare(args.runs)
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(rendered + '\n', encoding='utf-8')
    print(rendered)
