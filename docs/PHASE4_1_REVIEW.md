# Phase 4.1 review

## Outcome

Implemented deterministic provider routing and a PostgreSQL-backed health registry. Existing API routes and contracts remain unchanged. The application has no live provider adapters or AI-dependent HTTP endpoints yet. The router is available through the application factory and accepts injected mock adapters.

## Changes

- Provider health state, transition events and demand-driven recovery live under `backend/app/ai/providers`.
- Migration `0004_provider_health` adds the registry and append-only event table with row security and restricted client access.
- Provider-wide authentication and quota failures block all model and capability scopes for that provider. Rate limits and transient failures are normally scoped to the model and capability.
- The router uses configured priorities, capability and consent checks, explicit billing policy, bounded attempts and deadlines. It validates structured output and source identifiers.
- Structured error classification distinguishes explicit quota exhaustion, temporary rate limits, authentication failures and request-specific errors. Refusals and invalid requests stop fallback.
- Added a database-authorized operator CLI and [configuration and recovery guide](PROVIDER_HEALTH.md).
- Existing deterministic workflows remain available when the router returns the existing structured 503 error envelope.

## Verification

- Local suite after the final changes produced 61 passed and 4 skipped.
- The final PostgreSQL-enabled full suite produced 64 passed and 1 skipped in 174.74 seconds.
- A targeted run of the final provider health, routing and PostgreSQL tests produced 32 passed in 24.60 seconds.
- An earlier PostgreSQL-enabled run produced 61 passed, 1 failed and 1 skipped when the database closed a connection during an existing test’s setup. The failed test passed on retry and the subsequent full run passed.
- The first migration connection attempt failed. A connectivity check and retry succeeded. The migration was tested in a rolled-back transaction and then applied additively.
- Read-only Alembic metadata comparison found zero differences. Row security was enabled on both new tables.
- The PostgreSQL test reconstructs the registry through fresh session factories using rollback-only test data. A 16-thread memory-store test and a concurrent router test verify single-probe behavior.
- Dependency compatibility and whitespace checks passed. The private Supabase Storage test remained opt-in and was skipped.
- No live AI API calls were made.

## Decisions and limitations

The provider-wide scope assumes one credential and billing context per provider in this deployment. Separate accounts would need an additional non-secret account identifier. Quota exhaustion without a known reset requires an operator reset. Retry-After alone never establishes a quota reset.

Recovery uses row locks, generation fencing and expiring leases. Inconclusive probes retain their reservation until expiry. Healthy requests still require registry access. Database latency, contention and application clock skew should be measured before production use. A database outage fails AI routing closed.

The in-memory concurrency tests cover competing probes. A multi-process PostgreSQL contention benchmark and a full process restart were not performed. The PostgreSQL test verifies reconstruction from persisted rows inside an isolated transaction.

Actual SDK error mapping, model capabilities, consent collection and per-field provenance validation remain integration work for Phase 6. Provider error codes and billing policies can change. A configured free-tier allowlist cannot guarantee zero charges. AI_MODE remains mock and ENABLE_PAID_LLM remains false.
