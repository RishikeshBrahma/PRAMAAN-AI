"""Offline Track 4 diagnosis of TrajectDB span exports or a copied local database."""
import argparse
from collections import defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

QUERY = 'SELECT trace_id, span_id, parent_span_id, tool_name, name, start_ns, attributes FROM spans ORDER BY start_ns'
FAILURES = {'fail', 'failed', 'error', 'timeout', 'invalid', 'refusal'}


def validate(rows):
    if not isinstance(rows, list):
        raise ValueError('Expected a list of exported span rows')
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ('trace_id', 'span_id')):
            raise ValueError('Each span requires nonempty trace_id and span_id strings')
        key = (row['trace_id'], row['span_id'])
        if key in seen:
            raise ValueError('Duplicate span within a run')
        seen.add(key)
        if not isinstance(row.get('attributes', {}), dict):
            raise ValueError('attributes must be a JSON object')
        if type(row.get('start_ns', 0)) is not int:
            raise ValueError('start_ns must be an integer when supplied')
    return rows


def signals(row):
    attrs = row.get('attributes', {})
    evidence = []
    for field, value in [('attributes.outcome', attrs.get('outcome')),
                         ('attributes.status', attrs.get('status')),
                         ('status', row.get('status'))]:
        if isinstance(value, str) and value.lower() in FAILURES:
            evidence.append({'field': field, 'value': value})
    # The existing POC encodes outcomes in a terminal name suffix.
    name = row.get('name', '')
    if isinstance(name, str) and name.rsplit('_', 1)[-1].lower() in FAILURES:
        evidence.append({'field': 'name', 'value': name})
    return evidence


def tool(row):
    return row.get('tool_name') or row.get('name', '').rsplit('_', 1)[0] or 'unknown'


def diagnose(rows):
    runs = defaultdict(list)
    for row in validate(rows):
        runs[row['trace_id']].append(row)
    results = []
    for run_id, history in sorted(runs.items()):
        # Stable input order breaks timestamp ties; do not invent chronology.
        history = sorted(history, key=lambda r: r.get('start_ns', 0))
        lookup = {r['span_id']: r for r in history}
        findings = []
        for row in history:
            evidence = signals(row)
            if not evidence:
                continue
            parent = row.get('parent_span_id')
            visited = {row['span_id']}
            cause = None
            while parent in lookup and parent not in visited:
                visited.add(parent)
                ancestor = lookup[parent]
                if signals(ancestor):
                    cause = {'span_id': parent, 'relationship': 'failed_ancestor',
                             'evidence': signals(ancestor), 'certainty': 'hypothesis'}
                    break
                parent = ancestor.get('parent_span_id')
            findings.append({'span_id': row['span_id'], 'tool': tool(row), 'evidence': evidence,
                             'likely_preceding_cause': cause,
                             'limitation': 'Execution failure signal; causation and semantic correctness are not established'})
        results.append({'trace_id': run_id, 'step_count': len(history), 'findings': findings})
    return results


def compare(rows, good, bad):
    histories = [sorted([r for r in rows if r['trace_id'] == rid], key=lambda r: r.get('start_ns', 0))
                 for rid in (good, bad)]
    if not all(histories) or good == bad:
        raise ValueError('Comparison requires two distinct existing runs')
    left, right = histories
    differences = []
    for op, a, b, c, d in SequenceMatcher(None, [tool(r) for r in left], [tool(r) for r in right], autojunk=False).get_opcodes():
        pairs = zip(left[a:b], right[c:d]) if op == 'equal' else [(None, None)]
        for x, y in pairs:
            if op != 'equal' or (bool(signals(x)), x.get('attributes', {}).get('outcome')) != (bool(signals(y)), y.get('attributes', {}).get('outcome')):
                differences.append({'kind': op if op != 'equal' else 'outcome_changed',
                    'good_steps': [r['span_id'] for r in ([x] if x else left[a:b])],
                    'bad_steps': [r['span_id'] for r in ([y] if y else right[c:d])],
                    'evidence': {'good': signals(x) if x else [], 'bad': signals(y) if y else []}})
    return {'good_run': good, 'bad_run': bad, 'first_divergence': differences[0] if differences else None,
            'differences': differences, 'alignment': 'tool sequence, stable timestamp order',
            'limitation': 'Repeated tools and missing timestamps can make alignment ambiguous; payload differences are not compared'}


def metrics(rows, findings, labels):
    universe = {(r['trace_id'], r['span_id']) for r in rows}
    predicted = {(r['trace_id'], f['span_id']) for r in findings for f in r['findings']}
    truth = {}
    for item in labels:
        key = (item['trace_id'], item['span_id'])
        if key not in universe or key in truth or type(item['failed']) is not bool:
            raise ValueError('Labels must uniquely identify existing spans with boolean failed values')
        truth[key] = item['failed']
    tp = [k for k, v in truth.items() if v and k in predicted]
    fp = [k for k, v in truth.items() if not v and k in predicted]
    fn = [k for k, v in truth.items() if v and k not in predicted]
    return {'labeled_steps': len(truth), 'unlabeled_steps': len(universe) - len(truth),
            'true_positives': tp, 'false_positives': fp, 'missed_failures': fn,
            'tp': len(tp), 'fp': len(fp), 'fn': len(fn),
            'precision': len(tp) / (len(tp) + len(fp)) if tp or fp else None,
            'recall': len(tp) / (len(tp) + len(fn)) if tp or fn else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--export', type=Path)
    source.add_argument('--database', type=Path, help='Quiescent local TrajectDB file; queries a temporary copy')
    parser.add_argument('--labels', type=Path)
    parser.add_argument('--compare', nargs=2, metavar=('GOOD_RUN', 'BAD_RUN'))
    parser.add_argument('--synthetic', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output must be a new file')
    original = args.export or args.database
    before = hashlib.sha256(original.read_bytes()).hexdigest()
    if args.export:
        data = json.loads(original.read_text(encoding='utf-8'))
        rows = data['rows'] if isinstance(data, dict) else data
    else:
        import trajectdb
        with tempfile.TemporaryDirectory(prefix='pramaan-diagnosis-') as directory:
            copy = Path(directory) / original.name
            shutil.copy2(original, copy)
            with trajectdb.open(str(copy)) as db:
                rows = db.query(QUERY)['rows']
    validate(rows)
    findings = diagnose(rows)
    result = {'mode': 'synthetic' if args.synthetic else 'provided_runs', 'replay_executed': False,
              'source_sha256': before, 'runs': findings, 'comparison': compare(rows, *args.compare) if args.compare else None,
              'metrics': metrics(rows, findings, json.loads(args.labels.read_text(encoding='utf-8'))) if args.labels else None}
    if before != hashlib.sha256(original.read_bytes()).hexdigest():
        raise RuntimeError('Source changed during diagnosis; report not written')
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
    print(f"Diagnosed {len(findings)} runs; source unchanged. Report saved.")


if __name__ == '__main__':
    main()
