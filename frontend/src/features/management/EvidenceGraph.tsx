import type { DossierSnapshot } from '../worker/fixtures'

export function EvidenceGraph({ graph }: { graph: NonNullable<DossierSnapshot['intelligence']>['graph'] }) {
  return <>{graph.edges.map((edge, i) => <div className="evidence-link" key={i}>
    <span>{String(edge.source ?? 'Unknown')}</span><span aria-label="to">→</span>
    <span>{String(edge.target ?? 'Unknown')} · {String(edge.kind ?? 'link')}</span>
  </div>)}</>
}
