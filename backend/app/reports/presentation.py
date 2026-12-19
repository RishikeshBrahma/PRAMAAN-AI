"""Presentation-only views of an immutable dossier snapshot."""
from datetime import timezone
import json
from uuid import UUID

from app.reports.schemas import Report


def label(value):
    return str(value).replace('_', ' ').capitalize()


def date_label(value):
    if value.tzinfo:
        value = value.astimezone(timezone.utc)
    return value.strftime('%d %b %Y, %H:%M') + (' UTC' if value.tzinfo else '')


def value_label(value):
    if value is None:
        return 'Not recorded'
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, float):
        return format(value, '.12g')
    return str(value)


class ReportView:
    def __init__(self, report: Report):
        self.report = report
        self.observations = {o.id: o for o in report.observations}
        self.canonical = report.snapshot.canonical
        self.current = set(self.canonical.values())
        self.references = {}
        for prefix, items in (('E', report.evidence), ('O', report.observations)):
            for index, item in enumerate(items, 1):
                self.references[(prefix, item.id)] = f'{prefix}{index:02d}'
        self.evidence = {e.id: e for e in report.evidence}
        self.historical = set()
        latest = {}
        for obs in report.observations:
            if obs.status == 'confirmed':
                latest[obs.field_key] = max(latest.get(obs.field_key, 0), obs.revision)
            if obs.supersedes_id:
                self.historical.add(obs.supersedes_id)
        self.historical.update(o.id for o in report.observations if o.status == 'superseded'
                               or o.revision < latest.get(o.field_key, 0))

    def ref(self, prefix, identifier):
        if isinstance(identifier, str):
            try:
                identifier = UUID(identifier)
            except ValueError:
                pass
        return self.references.get((prefix, identifier), 'Reference unavailable')

    def sources(self, obs):
        refs = []
        for source in obs.sources:
            text = f'{self.ref("E", source.evidence_id)} · {label(source.modality)}'
            if source.locator:
                text += f' · {source.locator}'
            refs.append(text)
        p = obs.provenance
        if p:
            details = []
            if p.page_number:
                details.append(f'page {p.page_number}')
            if p.region:
                r = p.region
                details.append(f'image region ({r.x}, {r.y}, {r.width}, {r.height})')
            if p.page_region:
                r = p.page_region
                details.append(f'page region ({r.x0:g}, {r.y0:g}, {r.x1:g}, {r.y1:g})')
            if details:
                refs.append(', '.join(details))
        return '\n'.join(refs) or 'No source recorded'

    def observation_row(self, obs):
        confidence = self.report.snapshot.confidence.get(obs.field_key)
        value = value_label(obs.normalized_value)
        return (f'{label(obs.field_key)} · {self.ref("O", obs.id)}',
                value, obs.unit or '—', label(confidence.level) if confidence and obs.id in self.current else '—',
                self.sources(obs))

    def calculation(self, rule):
        inputs = []
        for key in rule.inputs:
            obs = self.observations.get(self.canonical.get(key))
            value = f'{value_label(obs.normalized_value)} {obs.unit or ""}'.strip() if obs else 'No canonical value'
            inputs.append(f'{label(key)} = {value}' + (f' ({self.ref("O", obs.id)})' if obs else ''))
        formula = {
            'rectangle_area': 'Area = first length in m × second length in m',
            'required': 'Check that all required inputs are confirmed',
            'source': 'Check required source modalities',
            'range': 'Check input against configured bounds',
            'tolerance': 'Check absolute difference against configured tolerance',
        }.get(rule.rule_id, 'Formula not recorded')
        result = value_label(rule.value) if rule.value is not None else 'No numeric result recorded'
        if rule.rule_id == 'rectangle_area' and rule.value is not None:
            result += ' m²'
        return formula, ', '.join(inputs) or 'No inputs recorded', result

    def dependency_paths(self):
        nodes = {n.get('id'): n for n in self.report.snapshot.graph.nodes}
        edges = self.report.snapshot.graph.edges
        paths = []
        # Follow only recorded dependency edges. Other relationships remain in the appendix.
        parents = {}
        children = {}
        for edge in edges:
            if edge.get('kind') == 'depends':
                parents.setdefault(edge.get('target'), []).append(edge.get('source'))
                children.setdefault(edge.get('source'), []).append(edge.get('target'))
        for key, node in nodes.items():
            if node.get('kind') != 'canonical':
                continue
            for oid in sorted(parents.get(key, [])):
                for eid in sorted(parents.get(oid, [])):
                    if nodes.get(eid, {}).get('kind') == 'evidence':
                        paths.append((self.ref('E', eid.removeprefix('evidence:')),
                                      self.ref('O', oid.removeprefix('observation:')),
                                      label(node.get('field_key', 'Field'))))
        rules = []
        for key, node in nodes.items():
            if node.get('kind') == 'rule':
                fields = [label(nodes.get(p, {}).get('field_key', 'Field')) for p in sorted(parents.get(key, []))]
                derived = [nodes[c] for c in children.get(key, []) if nodes.get(c, {}).get('kind') == 'derived']
                rules.append((fields, label(key.split(':')[2]) if len(key.split(':')) > 2 else 'Rule',
                              [value_label(d.get('value')) for d in derived]))
        return paths, rules

    def review_reference(self, identifier):
        ref = self.ref('O', identifier)
        return ref + (' (historical)' if identifier in self.historical else
                      ' (current)' if identifier in self.current else ' (non-canonical)')

    def summary(self):
        r = self.report
        review = label(r.review.outcome) if r.review else 'Awaiting review' if r.status == 'submitted' else 'Not submitted'
        rows = [
            ('Task', r.template.name + (' · Synthetic template' if r.template.simulated else '')),
            ('Work order', 'W01'),
            ('Template revision', str(r.template.version)),
            ('Dossier revision', str(r.version)),
            ('Prepared', date_label(r.created_at)),
            ('Submission status', 'Submitted · Immutable snapshot' if r.status == 'submitted' else 'Preview'),
            ('Evidence completion', 'Complete' if r.complete else 'Unresolved'),
            ('Unresolved issues', str(len(r.unresolved)) if r.unresolved else 'None recorded'),
            ('Expert review', review),
        ]
        if r.snapshot.issues:
            issues = list(dict.fromkeys(f'{label(i.field_key)}: {label(i.code)}' for i in r.snapshot.issues))
            rows.append(('Key issues', ', '.join(issues[:3]) +
                         (f' and {len(issues) - 3} more' if len(issues) > 3 else '')))
        return rows

    def findings(self):
        return [self.observation_row(self.observations[oid]) for _, oid in sorted(self.canonical.items())
                if oid in self.observations]

    def alternatives(self, historical):
        rows = []
        for obs in self.report.observations:
            if obs.id in self.current or (obs.id in self.historical) != historical:
                continue
            rows.append((f'{label(obs.field_key)} · {self.ref("O", obs.id)}',
                         f'{label(obs.status)} · Revision {obs.revision}',
                         f'Original: {value_label(obs.raw_value)} {obs.raw_unit or ""}\n'
                         f'Normalized: {value_label(obs.normalized_value)} {obs.unit or ""}\n'
                         + self.sources(obs)))
        return rows

    def review_rows(self):
        review = self.report.review
        if not review:
            return []
        rows = [('Reviewed', date_label(review.created_at))]
        for i, remark in enumerate(review.remarks, 1):
            refs = [self.review_reference(oid) for oid in remark.observation_ids]
            refs += [self.ref('E', eid) for eid in remark.evidence_ids]
            rows.append((f'Remark {i}', remark.text + '\nSources: ' + (', '.join(refs) or 'None linked')))
        return rows

    def technical(self):
        r = self.report
        def dump(obj):
            encode = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
            if isinstance(obj, dict):
                return '{\n' + ',\n'.join(f'{encode(k)}: {encode(v)}' for k, v in sorted(obj.items())) + '\n}'
            return encode(obj)
        identity = [('Dossier', str(r.id)), ('Work order W01', str(r.order_id)), ('Session', str(r.session_id)),
                    ('Template', str(r.template.id)), ('Worker', str(r.worker_id)),
                    ('Assigned reviewer', str(r.reviewer_id) if r.reviewer_id else 'None assigned')]
        if r.review:
            identity += [('Review', str(r.review.id)), ('Reviewer', str(r.review.reviewer_id)),
                         ('Review session revision', str(r.review.session_revision))]
        evidence = [(self.ref('E', e.id), f'ID: {e.id}\nModality: {e.modality}\nSHA-256: {e.sha256}\n'
                     f'Quality: {e.quality_status or "Not recorded"}\nSignals: {", ".join(e.quality_signals) or "None recorded"}')
                    for e in r.evidence]
        observations = [(self.ref('O', o.id), dump(o.model_dump(mode='json'))) for o in r.observations]
        graph = [('Node', dump(n)) for n in r.snapshot.graph.nodes] + [('Edge', dump(e)) for e in r.snapshot.graph.edges]
        audit = [(a.action, dump(a.model_dump(mode='json'))) for a in r.audit]
        planning = [('Planning trace', dump(r.snapshot.planning.model_dump(mode='json')))] if r.snapshot.planning else []
        return [('Identity index', identity), ('Evidence index', evidence), ('Observation records', observations),
                ('Complete graph records', graph), ('Submission-time audit references', audit),
                ('Planning records', planning)]
