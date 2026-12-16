from app.intelligence.schemas import Assessment, Issue, Observation


def assess(observations: list[Observation], issues: list[Issue]) -> Assessment:
    if issues:
        return Assessment(level='low', signals=tuple(sorted({i.code for i in issues})))
    if not observations:
        return Assessment(level='unknown', signals=('no_observations',))
    confirmed = [o for o in observations if o.status == 'confirmed']
    if not confirmed:
        return Assessment(level='low', signals=('unconfirmed',))
    reference = confirmed[-1]
    agreeing = [o for o in observations if o.status in {'confirmed', 'unconfirmed'}
                and o.normalized_value == reference.normalized_value and o.context == reference.context]
    sources = {s.evidence_id for o in agreeing for s in o.sources}
    signals = ['confirmed', 'source_linked'] if sources else ['confirmed']
    if len(sources) > 1:
        signals.append('multiple_evidence_records')
    quality = {q for o in agreeing for q in o.source_quality}
    signals.extend('quality_' + q for q in sorted(quality))
    if 'poor' in quality:
        return Assessment(level='low', signals=tuple(signals))
    acceptable = [o for o in agreeing if 'acceptable' in o.source_quality]
    corroborated = len(sources) > 1 and len(acceptable) > 1
    return Assessment(level='high' if corroborated else 'medium', signals=tuple(signals))
