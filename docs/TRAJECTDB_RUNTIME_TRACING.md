# Optional local TrajectDB workflow traces

PRAMAAN can write sanitized execution spans to the existing embedded TrajectDB
SDK. This is a development diagnostic sink only. PostgreSQL/Supabase remain the
authoritative source for sessions, observations, evidence, review and audit.
The feature is off by default and does not use a hosted TrajectDB service.

## Local setup

The SDK and native library are not installed by PRAMAAN's requirements. Point
the backend process at the existing local SDK checkout and native library, then
enable local tracing explicitly:

```powershell
$trajectRoot = 'C:\Users\rishi\Downloads\trajectdb'
$env:PYTHONPATH = "backend;.;$trajectRoot\sdk\python"
$env:TRAJECTDB_LIB_PATH = "$trajectRoot\target\release\trajectdb.dll"
$env:ENABLE_TRAJECTDB_TRACING = 'true'
$env:TRAJECTDB_PATH = 'local_data/pramaan-traces.tdb'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Use only `APP_ENV=local` or `APP_ENV=test`. The native store is opened at
startup. `local_data/` is Git-ignored. Use `TRAJECTDB_PATH=:memory:` for an
ephemeral trace database. Set `ENABLE_TRAJECTDB_TRACING=false` to disable it.
No API key is needed for embedded local storage.

## Querying a trace

An administrator can query a session trace through:

```text
GET /api/v1/sessions/{session_id}/trace
```

The trace ID is the session UUID. The route checks the administrator role and
the session through the existing task service before reading TrajectDB. A
disabled store returns `503 tracing_disabled`; an unavailable store returns
`503 trace_unavailable`. An empty span list means that the session has not
emitted a trace in this local database.

## Recorded data and failure behavior

The local trace includes parent and child span IDs, UTC start/end times,
durations, fixed span names, provider identifiers, model fingerprints, bounded
token and attempt metadata, outcome categories, and allowlisted validation or
error codes. It does not include evidence bytes, transcripts, personal data,
prompts, model outputs, free-form exception messages, credentials, or database
connection strings. Unknown attributes and unknown span names are filtered from
the admin response.

Relevant outcomes include `provider_error`, `timeout`, `validation_failure`,
`missing_evidence`, `contradiction`, and `needs_review`. Deterministic validation
is recorded separately from provider attempts so a successful model response
can still lead to a semantic validation failure. `needs_review` describes an
unresolved or escalated review boundary; an authorized expert escalation is not
classified as a runtime failure.

Span writes use a bounded background queue. Storage errors, queue saturation,
or SDK shutdown problems may drop diagnostic spans, but cannot fail a worker
request or alter workflow state. The API response is never reconstructed from
TrajectDB. Do not use trace completeness as an audit or evidence-retention
guarantee.

## Verification

The focused test module uses synthetic task state and an injected in-memory
store. To additionally exercise the installed native SDK, set
`PRAMAAN_TEST_TRAJECTDB_NATIVE=1` with the two local SDK variables above, then
run:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\unit\test_trajectdb_runtime.py -q -p evaluation.offline_guard
```

No hosted write, migration, deployment, live inference, or paid service is part
of this integration.
