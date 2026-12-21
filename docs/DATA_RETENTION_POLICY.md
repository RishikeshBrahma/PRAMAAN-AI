# Retention and authorized review

`PRIVACY_RETENTION_POLICY` accepts a JSON object of day thresholds. Defaults are provisional review targets and require owner approval. They do not trigger deletion.

| Category | Default | Handling |
| --- | --- | --- |
| Temporary audio | 1 day | Minimize temporary copies; original audio remains evidence |
| Temporary processing files | 1 day | Prefer memory and bounded temporary lifetimes |
| Rejected uploads | 0 days | Reject before storage where possible |
| Original evidence | 365 days | Preserve source bytes and references |
| Observations | 365 days | Preserve immutable revisions |
| Dossiers | 365 days | Preserve submitted snapshots and reviews |
| Audit | 730 days | Preserve append-only audit references |
| Traces | 14 days | Verify actual provider retention separately |

`Settings.privacy_retention_policy` validates thresholds. `review_due` evaluates age using timezone-aware timestamps and returns false for holds or referenced records. This is a review signal only. There is no deletion job, deletion endpoint or automatic enforcement of hosted retention in this phase. Existing data and storage objects are unchanged.

An authorized operator should inventory dependencies and holds, confirm applicable retention obligations with the data owner, obtain approval, and record the decision. Any future deletion mechanism must check live references, preserve required audit records and report failures. Remove eligible storage and database material only through an approved integrity-preserving procedure. Hosted trace deletion and retention require separate provider controls. Review orphaned storage after failed writes through the same authorized process.

## Operational review

1. The data owner and authorized retention reviewer inventory original evidence, observation and graph references, submitted dossiers, reviews, audit records and any holds. Preserve material needed for source grounding and open reviews.
2. The operator identifies temporary processing copies and rejected uploads. Remove only unreferenced copies under an approved procedure after checking holds. Rejected requests are normally stopped before storage. Failed database writes can leave storage orphans that need separate review.
3. The data owner authorizes any deletion and the authorized operator records the decision and scope. Check references again immediately before action. A deletion that would break a retained source reference requires a separately approved integrity-preserving plan.
4. Retain necessary audit identifiers, timestamps, action and authorization metadata without copying source content into the audit record. Record outcomes and failures. Review hosted retention separately with the provider.

No automatic deletion is enabled. Thresholds initiate review and do not confer deletion authority.
