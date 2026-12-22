# Phase 9.5 final migration and hosted verification

## Outcome

The authorized existing migration ran successfully on the confirmed development project on 22 December 2026. Revision changed from `0005_reviewer` to `0006_reports`. Hosted authentication, privacy and cross-role dossier workflow checks passed. Phase 9.6 has not started.

## Billing evidence

The project owner identified Hacktivators / PRAMAAN-AI, reference `rzzsmrstfoeeygolwnvy`, eu-west-1. The correct organization dashboard was checked again for the 22 December 2026–22 January 2027 cycle. It showed Free Plan, no exceeded quota, no overage billing and spend cap enabled. The All projects usage display showed database 0.028/0.5 GB, egress 0/5 GB, cached egress 0/5 GB, storage 0/1 GB, MAU 0/50,000, log ingestion 0/1 GB, edge invocations 0/500,000 and realtime messages 0/2,000,000. Displayed zeros may be rounded. The separate invoice page and exact post-test charges were not independently verified. No paid service was invoked and no billing settings were changed.

## Migration safety

- Confirmed local project URL, JWT issuer, JWKS and database target match, with TLS required. Hosted PostgreSQL 17.12 returned SELECT 1.
- Compared the hosted private schema with the isolated revision 0005 baseline, including tables, columns, constraints, indexes, triggers and functions. No unexpected structural drift was found.
- Inspected the existing migration and [generated SQL](phase9_5/0006_reports.sql). It adds reports and expert reviews, foreign keys, uniqueness and version checks, immutable row and truncate triggers, RLS and privilege revocation. It requires no extension, table removal or data rewrite.
- Rehearsed 0005 → 0006 in isolated PostgreSQL 17 with synthetic existing records. Verified preservation, references, constraints, RLS and immutability. Only the existing 0006 revision was applied on the hosted database, using Alembic with bounded lock and statement timeouts.
- Post-check confirmed the revision, both new tables, enabled RLS and four enabled immutable triggers. Neither anon nor authenticated has table privileges on the new tables. Six profiles remained; sessions, evidence, observations, reports and reviews returned to zero after rollback-only tests. Backend readiness and SELECT 1 passed.
- A local encrypted Windows DPAPI backup of the pre-migration private schema/data and version table was verified and restored into an isolated cluster. The rehearsal removed only unsupported Supabase pg_attver column options from the in-memory restore SQL and used no-owner/no-ACL restore. Recovery requires the original Windows user and separate review/restoration of grants. Keep the ignored backup secure. Use an isolated restore and a reviewed forward repair if needed. The migration does not support automatic downgrade.

## Hosted verification

Existing development identities authenticated with real Supabase Auth, JWT verification and backend-authoritative /me. Refresh, sign-out, unauthenticated rejection and role restrictions passed. The hosted browser flow created and assigned a synthetic order, started the worker session, recorded and confirmed evidence, submitted a dossier, requested expert rework, corrected evidence, submitted a second version and recorded expert review. The supervisor inspected final status. Admin reads and worker denial were checked.

The hosted dossier check additionally exercised conflicting and missing evidence, blocked submission, confirmation, duplicate submission, unauthorized dossier and original access, stale review and concurrent requests. The test harness serialized requests on one rollback-only database connection. It verified application behavior but does not prove independent hosted transaction races. A fresh app instance read the persisted state on that connection. A full process restart and independent concurrency were verified against isolated local PostgreSQL. Committing immutable hosted test records to verify a separate process would leave permanent records, so that was not done.

Private storage upload and authorized retrieval passed. Cross-assignment access returned 404, anonymous access 401, unauthorized writes 403, sensitive input and unknown fields 422. Direct public and cross-user object access were denied. Test-created storage objects were removed and database test transactions rolled back. The application serves originals through authorized routes and does not issue signed URLs, so signed-URL expiry was inapplicable.

The database advisor showed zero errors and five existing warnings. These concern mutable search paths on the two private rejection functions, public and signed-in execution of the SECURITY DEFINER rls_auto_enable function, and disabled leaked-password protection. The new tables produced informational RLS-without-policy notices. They are private and client table privileges are revoked. These existing advisor warnings require separate review; no unrelated security configuration was changed.

## Regression

| Check | Result |
| --- | --- |
| Backend regression in isolated PostgreSQL | 212 passed, 15 skipped, one LangGraph deprecation warning |
| Explicit local PostgreSQL integration run | 8 passed, one warning |
| Hosted privacy and dossier verification | Passed |
| Hosted cross-role browser workflow | Passed |
| TypeScript, ESLint, production build | Passed; existing Zod pure-annotation build warnings |
| Vitest | 38 passed |
| Playwright mock journeys | 38 passed |
| Production responsive browser checks | 57 passed across Chromium, Firefox and WebKit |
| Local production live UI with isolated PostgreSQL | Passed, including PDF upload, cross-role rework and review |

Hosted browser requests were serialized by the rollback harness and sometimes took 7–18 seconds. These timings are not production latency measurements. Production responsive checks use the local mock build. Hosted browser flow used the live integration. No hosted screenshots containing identity information were retained.

The production mock layout matrix covers 320–1920 px at 13 widths. The hosted worker flow also checked layout at those widths. A fresh local Chromium preview measurement found 91,784 gzip bytes of initial JavaScript. Three-run landing medians were 34 ms load and 88 ms LCP locally, and 4,405 ms load and 4,748 ms LCP under 4× CPU throttling and 150 ms / 200 Kbit/s network emulation. These lab results exclude hosted API latency. Role modules remain deferred. No production frontend code changed during final verification.

Expired-session and backend-unavailable behavior was covered by local automated tests; no hosted token was deliberately held until expiry. Public demo isolation and sign-out cleanup were covered by the frontend regression suite. The frontend test harness allows a longer asynchronous wait for deferred imports on slower test machines.

### Individually accounted skips

The full regression deliberately disables optional hosted access and optional local integrations. The separate PostgreSQL run covered the five database tests below.

| Test | Reason and follow-up |
| --- | --- |
| `test_documents.test_real_local_pdf_ocr` | Local Tesseract opt-in; not run |
| `test_vision.test_local_tesseract_synthetic_photo` | Local Tesseract opt-in; not run |
| `test_freemodel_postgres.test_accounting_is_atomic_and_survives_new_connections` | Explicit PostgreSQL binary required; passed separately |
| `test_multimodal_readiness.test_multimodal_actual_application_restart` | Explicit PostgreSQL binary required; passed separately |
| `test_privacy_postgres.test_privacy_persistence_across_process_restart` | Explicit PostgreSQL binary required; passed separately |
| `test_reports_postgres.test_dossier_restart_rework_and_review` | Explicit PostgreSQL binary required; passed separately |
| `test_supabase_storage.test_private_storage_synthetic_probe` | Hosted opt-in; separate bounded hosted privacy verification passed |
| `test_workflow_scenario.test_workflow_restart_on_disposable_postgres` | Explicit PostgreSQL binary required; passed separately |
| `test_phase62.test_optional_future_agi_sdk_with_local_exporter` | Optional fi_instrumentation SDK unavailable |
| `test_phase68.test_local_sdk_workflow_and_freemodel_fallback` | Optional fi_instrumentation SDK unavailable |
| `test_phase68.test_local_workflow_latency_measurement` | Optional OpenTelemetry SDK unavailable |
| `test_phase68.test_batch_export_failure_is_non_blocking[invalid_credentials]` | Optional OpenTelemetry SDK unavailable |
| `test_phase68.test_batch_export_failure_is_non_blocking[rate_limit]` | Optional OpenTelemetry SDK unavailable |
| `test_phase68.test_batch_export_failure_is_non_blocking[timeout]` | Optional OpenTelemetry SDK unavailable |
| `test_phase68.test_batch_export_failure_is_non_blocking[unavailable]` | Optional OpenTelemetry SDK unavailable |

No live AI or hosted telemetry was used. Physical-device testing, optional OCR and telemetry SDK checks, independent hosted concurrency and invoice verification remain outside the verified coverage. See the [integration guide](frontend/LIVE_API_INTEGRATION.md) for operational limits.

## References

[Supabase cost control](https://supabase.com/docs/guides/platform/cost-control), [RLS](https://supabase.com/docs/guides/database/postgres/row-level-security), [backups](https://supabase.com/docs/guides/platform/backups), [advisors](https://supabase.com/docs/guides/observability/advisors).
