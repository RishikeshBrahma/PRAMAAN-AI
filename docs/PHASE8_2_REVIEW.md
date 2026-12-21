# Phase 8.2 review

## Audit

| Area | Status | Finding |
| --- | --- | --- |
| Task templates | Partial | Registered synthetic policies now constrain fields, modalities and purpose. Official task policy awaits the organizer pack. |
| Evidence ingestion | Implemented | Assignment checks, field binding, purpose checks, duplicate object reuse and private storage. Legacy requests retain broader field binding. |
| Observation schemas | Implemented | Registered fields, source binding, sensitive-value checks and immutable confirmation history. |
| Evidence graph | Implemented | Existing source and revision links retained. Graph access follows session authorization. |
| Next Best Evidence | Implemented | Issue-based planning excludes completed fields from collection and requests confirmation for pending observations. |
| LangGraph workflow | Implemented | Existing authorized services remain the authority for each node. |
| Provider routing and consent | Partial | Capability and provider scopes intersect consent and existing billing gates. Provider-side retention needs owner review. |
| Sarvam speech | Partial | Consent and source binding enforced. Original audio can contain unrecognized personal information. |
| Vision and documents | Partial | External image metadata stripped, text fragments scoped and OCR views filtered. Pixels and original documents require human review. |
| Supabase storage | Partial | Existing private storage and authorized retrieval retained. Original metadata remains in private evidence. Live storage was not tested. |
| Revisions and audit | Implemented | Existing immutable history and audit mechanisms preserved. |
| Future AGI | Partial | Existing allowlist and disabled hosted export in tests. Hosted retention and upstream settings require separate verification. |
| React capture | Partial | Contextual notice and manual alternative; existing mock capture has no hardware activation or background recording. Live capture requires a future consent review. |
| Retention | Partial | Configurable review thresholds and hold/reference checks. Authorized deletion and hosted enforcement remain operational work. |

## Decisions and compatibility

The API adds optional field selection and a collection purpose to text and multipart uploads. The OpenAPI contract and generated TypeScript definitions reflect these additions. Existing clients may omit them. No database migration is needed because policy bindings use existing evidence quality metadata. Original evidence bytes, hashes and immutable observations remain unchanged. Legacy sources without policy bindings may be reviewed manually and cannot be sent externally.

See [data minimization](DATA_MINIMIZATION_POLICY.md), [retention](DATA_RETENTION_POLICY.md) and [threat model](PRIVACY_THREAT_MODEL.md) for data flow and remaining risks.

## Verification

Local synthetic tests only. No live inference, hosted traces, paid requests, real personal data or destructive database operations were used.

- Backend `pytest backend/tests` passed 194 tests, with 20 skipped and one warning. Skips cover opt-in PostgreSQL, Supabase and local OCR tests plus unavailable Future AGI/OpenTelemetry SDK tests.
- Frontend typecheck, ESLint and production build passed. Vitest passed 28 tests across eight files. The build reported dependency annotation and chunk-size warnings.
- API tests covered field binding, unauthorized access, duplicate references, correction purpose and manual fallback. Unit tests covered pattern filtering, metadata stripping, scope restrictions, retention and planning.
- PostgreSQL and hosted storage persistence were not exercised. Duplicate aliases use unique database keys and resolve to the original private object after session and hash checks.

## Remaining work

Obtain the official task pack and owner-approved retention periods. Review provider processing and retention terms before enabling external processing. Add operational review of original metadata, holds, orphaned objects and hosted trace retention. Pattern matching cannot guarantee detection of personal information in text, images or audio. Review ambiguous sources manually.
