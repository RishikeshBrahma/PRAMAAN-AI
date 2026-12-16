# Phase 3 verification

## Implemented

- SQLAlchemy models and PostgreSQL repositories for profiles, template versions, work orders, assignment history, sessions, evidence metadata, idempotency and audit events.
- An additive Alembic migration creates the `pramaan` schema. Row security is enabled on all eight tables, direct access by the `anon` and `authenticated` roles is revoked, and an audit trigger rejects changes and truncation.
- Supabase JWT verification uses project JWKS with an explicit ES256 and RS256 allowlist. Roles are loaded from application profiles and assignments are checked in the service layer.
- Private storage accepts original evidence through the contracted upload and text routes. Objects use generated keys, uploads prohibit overwrite, and metadata records a SHA-256 hash. Evidence remains in `received` state until processing is implemented.
- Idempotency responses and audit events are written in the same database transaction as the mutation. PostgreSQL advisory locks serialize requests with the same idempotency scope and row locks protect work order transitions.
- Operator commands create profiles and the explicitly synthetic local template without modifying existing records.

## Verification results

The configured database returned `SELECT 1`. Before migration, the PRAMAAN schema and migration table were absent. The migration passed in a transaction that was rolled back, then the additive migration was applied and verified at revision `0001_foundation`. No destructive migration or database cleanup was run.

The Supabase Auth settings endpoint returned 200. The configured JWKS returned one ES256 signing key. The service credential could list buckets. The configured bucket was absent, so it was created with public access disabled and verified private. The storage adapter readiness check passed against that bucket.

The configured application returned 200 for health and readiness and 401 for a request without a token. The database reported row security enabled for all PRAMAAN tables, an audit guard present, and no schema access for the `anon` and `authenticated` roles.

Checks run on Python 3.11.15

- With `RUN_POSTGRES_TESTS=1` and `RUN_SUPABASE_STORAGE_TESTS=1` set, `python -m pytest -q` passed **17 tests**. The PostgreSQL test exercises orders, assignments, sessions, evidence metadata, idempotency and audit events in a transaction that is rolled back. Phase 2 tests remain included.
- `python -m alembic check` reported no new upgrade operations after aligning an index name in the models.
- `python -m pip check` and `python -m compileall -q backend/app backend/migrations backend/tests` passed.
- The generated OpenAPI document passed `openapi-spec-validator`, and contract tests cover the implemented routes and payloads.
- JWT tests use locally generated signing keys and reject invalid claims and algorithms. Storage write and retry behavior is covered with HTTP mocks. A live private storage round trip retained the synthetic object `verification/phase3-storage-probe-v1.txt` for repeatable verification.

## Limits and remaining work

No real user access token was available for an authenticated end to end API request. The storage round trip used the server credential and a synthetic probe, not a worker session. Provision real application profiles for Supabase users before using the workflow.

The PostgreSQL lifecycle test rolls back its synthetic records. It verifies reads through fresh repository instances within that transaction. The synthetic template was created separately as a local fixture and remains in the configured database. Production environments exclude simulated templates.

An upload can succeed before a database transaction fails. Retrying the same request uses the same object key and verifies the stored bytes. An abandoned upload may require an approved retention process. The organizer task pack remains unavailable. Phase 4 has not begun.
