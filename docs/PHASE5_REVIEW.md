# Phase 5 review

## Outcome

The temporary Streamlit console is implemented in `test_ui`. It uses the existing HTTP API for authentication, work assignment, evidence upload, manual observation entry, confirmation and correction, workflow inspection, next actions and evidence graphs. It does not access backend modules or the database at runtime. The production React frontend remains separate.

The provider router, registry, billing controls and circuit breaker were left unchanged. An offline developer harness injects fake adapters into the existing router and writes a fixed-field report for the diagnostics panel. The panel has no live provider connection or production endpoint.

## PostgreSQL investigation

The earlier Phase 4.1 failure occurred when PostgreSQL closed a newly established connection during SQLAlchemy initialization. The first migration connection had also failed before succeeding on retry. Three independent engine connections and pooled reuse each completed `SELECT 1` in the Phase 5 investigation. Independent checks took approximately 10.05, 7.98 and 7.69 seconds. The PostgreSQL-enabled regression run subsequently passed.

The existing engine uses connection pre-ping, a 10-second connection timeout and TLS for remote hosts. Pre-ping can detect stale pooled connections, but cannot prevent a server or network path from closing a fresh connection. The underlying cause remains unconfirmed without server or pooler logs. Check those logs against the failure time and monitor connection setup latency before changing retry behavior. No database configuration or routing architecture was changed.

## Verification

- Backend regression suite with `RUN_POSTGRES_TESTS=1` passed 64 tests and skipped 1 in 133.83 seconds. The skipped test requires explicit private Supabase Storage opt-in.
- The backend suite includes contract comparisons and response validation for implemented routes. An operation inventory found 17 shared operations with matching operation IDs. Five reference operations remain unimplemented for later workflows, covering submission, provider attempts and reports. The generated API adds readiness. The generated OpenAPI document passed the OpenAPI spec validator.
- The supplied reference OpenAPI document failed spec validation because the POST operation for `/sessions/{session_id}/observations` lacks its required `session_id` path parameter declaration. The reference was left unchanged. The generated API declares it correctly. The contract owner should add the required path parameter to the reference.
- Five console tests passed using Streamlit AppTest and mocked HTTP. They cover supervisor assignment, worker capture and confirmation, graph and diagnostics display, failed login, token refresh and safe error handling.
- The local HTTP smoke test passed 20 requests against an isolated Uvicorn API. It exercised idempotent creation, assignment, file and text evidence, conflicting observations, confirmation, graph and next action, and denied an unassigned worker. The final run measured median request latency of 31.4 ms and maximum of 75.4 ms. This measures local in-memory behavior only.
- A development Supabase sign-in through the console client succeeded for supervisor and worker. Both profiles were verified through the local HTTP API backed by PostgreSQL. Worker token refresh and anonymous access rejection also passed. No credentials were printed.
- A headless Streamlit server returned a ready agent session with a UI tree. The console was also exercised through AppTest. Browser rendering of the interactive graph was not visually inspected.
- Type checks passed for the new Python files. Both virtual environments passed dependency compatibility checks. Git whitespace checks passed.
- The five offline provider scenarios matched the generated fixture. No live AI provider calls were made. `AI_MODE=mock` and `ENABLE_PAID_LLM=false` remain in effect.

## Decisions and limitations

- The console uses the existing API, including its role checks and idempotency requirements. It keeps tokens in per-session memory and uses a publishable key for Supabase sign-in. Logout clears local state without revoking the server-side session.
- Observation entry is manual. No extraction, professional approval, report generation or review workflow was added. Test templates and observations must be synthetic or authorized.
- The offline diagnostics report is a snapshot of injected mock scenarios. It does not show live provider availability, actual quotas or billing.
- The persistent provider registry depends on PostgreSQL and fails AI routing closed when unavailable. Deterministic endpoints still depend on their own repository. Provider-wide scopes assume one account and billing context per provider. Live SDK error codes, response headers and quota reset semantics remain unverified. See [provider health](PROVIDER_HEALTH.md).
- The storage integration test was not rerun against the live bucket. The local upload smoke used in-memory storage.

## Files

- `test_ui/app.py`, `test_ui/api_client.py`, `test_ui/requirements.txt` and `test_ui/README.md` provide the console and setup instructions.
- `test_ui/tests/` contains console tests and the local HTTP smoke test.
- `backend/app/devtools/provider_diagnostics.py` and `test_ui/fixtures/provider_diagnostics.json` provide the offline diagnostics harness and report.
- Root README, authentication, provider health and development progress documentation were updated.

## Remaining items

Resolve the reference contract parameter omission with its owner. Investigate connection closures with PostgreSQL or pooler logs if they recur. Live provider classification and account-level billing verification remain future integration work. The console has no production deployment support.
