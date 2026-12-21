# Privacy threat model

| Threat | Existing or added mitigation | Residual risk |
| --- | --- | --- |
| Unnecessary collection | Registered task policies, field binding, issue-based planning and explicit correction purposes | Ambiguous legacy requests are rejected; novel duplicates require review |
| Cross-assignment disclosure | Server-side role and assignment checks, private storage and audited reads | Privileged storage credentials and operator access require separate controls |
| Personal identifiers in text | Pattern rejection and redaction, bounded labelled fragments | Names, addresses, other scripts and unusual formats may escape detection |
| Image metadata or audio disclosure | Metadata-free external image copies, explicit consent and provider scope checks | Original private evidence retains metadata; pixels and audio can contain personal information |
| Provider fallback disclosure | Capability-scoped allowlist intersected with approvals and billing controls | Provider processing and retention require independent review |
| Telemetry leakage | Allowlisted numeric and enumerated attributes, sanitized errors | SDK configuration and external infrastructure need continuing review |
| History tampering | Immutable observation revisions, dossier snapshots and audit references | Retention and legal holds require operational ownership |

For uncertain content, stop external processing, review the source and use a typed note or recapture. Do not include real personal data in tests. This assessment makes no compliance certification. Review threat assumptions before onboarding real task packs or external providers.
