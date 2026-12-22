# Phase 8.2.1 privacy enforcement and persistence review

## Outcome

Local enforcement and persistence verification passed. Hosted Supabase verification remains blocked. No live inference, hosted traces, paid requests, real personal data, migrations or production database writes were used.

## Enforcement

- Text and multipart uploads resolve the assigned session's registered policy before storage. Ambiguous legacy requests now require explicit field selection. Single-field legacy requests remain compatible when eligible.
- Completed fields require an explicit correction purpose and prior observations. New records retain the selected fields, purpose and policy version. Extraction and observation recording check source binding.
- External processing rechecks the current policy version, fields and modality. Missing or old bindings require manual review. Existing authorized historical reads and original bytes remain intact.
- The existing consent, provider scope, billing and refusal controls remain in force. Offline adapters verified restricted fallback and bounded document text payloads.
- Pattern filtering now recognizes decimal digits in Hindi and Odia as well as ASCII. Synthetic tests cover phone, email, Aadhaar-like and PAN-like strings, task identifiers and measurements. PDF views redact matching text and external image copies remove metadata.

## Persistence and storage

An explicitly selected PostgreSQL 17 installation created an isolated loopback cluster in a temporary directory. The test created ORM tables in that new cluster, seeded synthetic profiles and a registered task, and ran two separate application processes. It verified policy-bound uploads, concurrent duplicate and idempotent requests, assignment isolation, redacted PDF analysis and a confirmed source-linked observation, immutable application-level report history, audit metadata, review and rework after restart. The temporary cluster was stopped and removed. This test does not verify migration-installed database triggers or the configured remote database.

The configured database and storage point to Supabase, but the configured project could not be matched to the projects visible through the connected account. The configured project’s free allowance and environment ownership could not be confirmed. No hosted database or storage probes were made. Obtain owner confirmation of the exact development project, authorization and available free allowance before testing it.

Offline storage tests verified refusal of a public bucket, authenticated reads and no public or signed URL use. API tests verified rejected uploads do not write objects and exact duplicates reuse storage. Hosted upload, retrieval, cross-assignment isolation and cleanup remain unverified. The application currently serves authorized reads through the API and does not issue signed URLs, so signed URL expiry was not exercised. No hosted artifacts were created or removed.

## Verification commands and results

Commands run from the repository root in PowerShell with mock mode and live services disabled.

```powershell
$env:PYTHONPATH = "$PWD\backend;$PWD"
$env:AI_MODE = 'mock'
$env:ENABLE_PAID_LLM = 'false'
$env:ENABLE_FUTURE_AGI = 'false'
$env:ENABLE_LIVE_LLM = 'false'
$env:ENABLE_LIVE_SPEECH = 'false'
$env:ENABLE_LIVE_VISION = 'false'
$env:ENABLE_FREEMODEL = 'false'
$env:RUN_POSTGRES_TESTS = '0'
$env:RUN_SUPABASE_STORAGE_TESTS = '0'
Remove-Item Env:PRAMAAN_TEST_POSTGRES_BIN -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m pytest backend/tests -q --disable-warnings --tb=short
```

205 passed, 0 failed, 21 skipped, 1 warning. Skips include 11 opt-in PostgreSQL tests, one hosted storage test, two local OCR tests and seven tests requiring optional Future AGI/OpenTelemetry SDKs. The warning concerns LangGraph's future serializer default.

```powershell
$env:PRAMAAN_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\17\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests/integration/test_privacy_postgres.py -q --tb=short --disable-warnings
Remove-Item Env:PRAMAAN_TEST_POSTGRES_BIN
```

1 passed, 0 failed, 0 skipped, 1 warning. The isolated test uses ORM table creation only in its own new cluster.

From `frontend`, with `CI=1`, `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run test`, `npm.cmd run build` and `npm.cmd run e2e` all passed. Vitest passed 28 tests across 8 files and Playwright passed 38 tests. The build reported existing dependency annotation and chunk-size warnings. Test-generated screenshot changes were reverted.

## Limitations and readiness

Pattern matching can miss names, addresses, unusual identifiers and mixed scripts, and can flag legitimate long numbers. Pixels, audio, embedded file metadata and original PDFs may contain personal data. Human review and recapture remain necessary. Original evidence stays private and unchanged. Provider-side retention and upstream processing remain unverified.

Retention thresholds trigger review only. The data owner authorizes deletion, and an authorized operator checks holds and references and records the decision. Preserve source grounding, submitted dossiers and necessary audit metadata. See [retention procedure](DATA_RETENTION_POLICY.md).

Phase 9.5 readiness is conditional on hosted project and allowance verification, owner-approved task policies and retention periods, and provider data-handling review before enabling live processing. Phase 9.5 has not begun.

## Phase 9.5 hosted follow-up

The owner confirmed the development project and organization-wide Free allowances. Hosted private storage, access restrictions, sensitive input rejection and idempotent replay passed with synthetic evidence. See the [Phase 9.5 review](PHASE9_5_REVIEW.md) for the bounded verification and remaining migration blocker.
