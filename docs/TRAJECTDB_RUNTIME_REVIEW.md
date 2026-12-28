# PRAMAAN AI — Optional local TrajectDB runtime tracing review

## Result

Implemented an opt-in local embedded TrajectDB sink for the existing FastAPI
session routes, LangGraph orchestration, provider attempts and deterministic
intelligence checks. `ENABLE_TRAJECTDB_TRACING=false` remains the default.
The feature is restricted to `APP_ENV=local` or `test`; Future AGI configuration,
AI routing, task state, and PostgreSQL/Supabase authority are unchanged.

Workflow trace IDs use the existing session UUID. The local store records
parent/child span IDs, UTC start and end times, duration, fixed span names,
provider and model fingerprint metadata, outcome, and allowlisted validation or
error codes. Instrumentation covers LangGraph nodes and invocation,
normalization, contradiction checks, and each configured deterministic rule.
The final orchestration outcome is derived from the saved session state, so a
successful provider attempt can still be followed by a traced contradiction,
missing-evidence or validation outcome. Explicit expert escalation is recorded
as `needs_review` with `safe_escalation`, not as a runtime failure.

The `GET /api/v1/sessions/{session_id}/trace` route is administrator-only and
checks the session through the existing task service. Its response is limited
to sanitized span metadata. TrajectDB does not decide or reconstruct
application state.

## Reliability and privacy

Local writes use a 512-span non-blocking queue. Queue saturation, native write
errors, and shutdown errors are logged only as fixed event names and do not
interrupt worker requests. Trace reads return a safe 503 when disabled or
unavailable. Unknown attributes and span names are not returned. Raw evidence,
transcripts, prompts, model responses, personal information, secrets and
free-form exception messages are excluded.

No migration or application database was added. The embedded file defaults to
`local_data/pramaan-traces.tdb`, which is Git-ignored. The installed SDK and
native library remain development environment prerequisites and are not added
to the project requirements. The native SDK holds an exclusive lock on a
persistent file, so multiple backend worker processes must not share one
enabled trace file. Diagnostic spans can be dropped and are not an immutable
audit record.

## Verification results

- Python compilation: passed (`compileall` over `backend/app`).
- Full backend suite: **266 passed, 27 skipped**, one existing LangGraph
  deprecation warning. Skips cover explicit PostgreSQL, Supabase Storage,
  Tesseract, Future AGI/OpenTelemetry optional packages, and native TrajectDB
  opt-ins.
- Focused runtime, API contract, workflow and observability tests with the
  existing embedded TrajectDB DLL explicitly enabled: **22 passed, 1 skipped**.
  The skip is an optional OpenTelemetry SDK test; native embedded SDK open,
  ingest, query and close succeeded.
- Added synthetic coverage for session UUID and parent span linkage, admin
  authorization, successful provider output followed by deterministic
  contradiction, safe expert escalation, write failure isolation, default-off
  behavior and development-only configuration.
- No live AI inference, hosted tracing, hosted database/storage operation,
  migration, deployment or paid service was used.

## Remaining limits

The local SDK/native library must be supplied through `PYTHONPATH` and
`TRAJECTDB_LIB_PATH`. TrajectDB failure or queue saturation can leave an
incomplete trace. Existing span coverage begins when a session UUID is
available; session creation itself has no session trace ID yet. The admin trace
endpoint is unavailable while the feature flag is off. Operational retention
for local trace files remains a development environment responsibility.
