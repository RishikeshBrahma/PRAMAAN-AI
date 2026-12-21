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
