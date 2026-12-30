# Development progress

## Phase 1

Completed the project scaffold, Python 3.11 environment, dependency configuration and contract review. The original results are in [Phase 1 review](PHASE1_REVIEW.md).

## Phase 2

Implemented the FastAPI application factory, settings, request logging, CORS and error handling. Added health and readiness endpoints, typed DTOs, local JWT authentication, a synthetic task template, work orders, assignment and session start and resume APIs.

The service enforces role and ownership checks. Mutations require idempotency keys and reject reuse with a different payload. The in-memory repository serializes mutations and preserves one session per order. Its data resets on process restart. The readiness endpoint is an addition to the supplied contract and checks the local repository and mock signing configuration.

The contract tests compare implemented operations, security, required fields, types and response payloads with the supplied OpenAPI contract. The site field accepts 1 to 200 characters as a local input limit. Remaining evidence, report and review routes belong to later phases.

Verification on Python 3.11.15

- `python -m pytest -q` passed 10 tests.
- `python -m pip check` reported no broken requirements.
- The generated OpenAPI document passed `openapi-spec-validator`.
- A local Uvicorn HTTP smoke run returned 200 for readiness, 201 for order creation and 200 for assignment and session start.
- Core dependencies were present. `jsonschema` and its dependencies were added for contract tests, and the core lock snapshot was refreshed.

Phase 3 remains open. PostgreSQL persistence, migrations, Supabase JWT verification and private storage require a disposable environment and authorized configuration. The organizer task pack remains unavailable. The only template is explicitly synthetic. See [authentication design](AUTHENTICATION.md) for the proposed client flow.

## Phase 3

Implemented PostgreSQL repositories and SQLAlchemy models, the initial Alembic migration, Supabase JWT verification, private evidence storage, persistent idempotency and append only audit events. Evidence upload and text routes retain original bytes and record metadata with a SHA-256 hash. Processing remains pending.

The additive migration was applied to the configured database. The private bucket was created and verified. The local configuration now selects PostgreSQL and Supabase authentication. The synthetic template remains marked as simulated and unapproved.

The full suite passed 17 tests with PostgreSQL and Supabase Storage tests enabled. The migration matched the SQLAlchemy metadata, and the configured application passed readiness. See [Phase 3 verification](PHASE3_REVIEW.md) for the checks and remaining integration limits.

## Phase 4

Implemented typed observations, evidence quality checks, unit normalization, dependency graphs, registered validation rules, contradiction detection, confidence assessment, action planning and workflow transitions. Added immutable PostgreSQL observation history and intelligence snapshots, plus the observation and confirmation API routes. The synthetic rectangle fixture exercises conflict resolution and recomputation.

See [Phase 4 review](PHASE4_REVIEW.md) for verification results, limitations and the remaining organizer task pack dependency. AI providers and orchestration remain disabled.

## Phase 4.1

Added persistent provider health, deterministic capability and billing policy checks, bounded fallback and demand-driven recovery. The router uses injected mock adapters during this phase. See the [provider health guide](PROVIDER_HEALTH.md) and [Phase 4.1 review](PHASE4_1_REVIEW.md).

## Phase 5

Added a temporary HTTP-only Streamlit console for assignment, evidence capture, manual observations, confirmation, workflow inspection and graph visualization. Provider diagnostics use offline injected mock adapters. The provider router and production API contracts remain unchanged. See the [Phase 5 review](PHASE5_REVIEW.md) and [console setup](../test_ui/README.md).

## Phase 6.1

Added opt-in HTTP text adapters for Groq, Gemini and OpenAI with structured candidate validation and usage metadata. Corrected the reference OpenAPI path parameter. Verification uses mock transports only. See the [Phase 6 review](PHASE6_REVIEW.md). Later subphases remain pending.

## Phase 6.2

Added gated provider verification, expanded deterministic error classification, optional metadata-only Future AGI tracing and administrator diagnostics. PostgreSQL regression passed 97 tests with 2 skipped. Six Streamlit tests passed. No live provider requests or hosted traces were sent. See the [Phase 6 review](PHASE6_REVIEW.md) for limitations and [Future AGI setup](FUTURE_AGI_INTEGRATION.md).

## Phase 6.3

Added bounded Sarvam speech adapters, source-linked transcription, reviewable extraction suggestions, typed input fallback and push-to-talk testing. See the [Phase 6.3 review](PHASE6_3_REVIEW.md) for verification and limitations. Live speech verification remains pending approval and account configuration.

## Phase 6.4

Added local-first image analysis, optional Tesseract OCR, gated vision adapters, source-linked candidates and camera testing. See [Phase 6.4 review](PHASE6_4_REVIEW.md) for configuration, verification and limitations.

## Phase 6.5

Added local-first PDF extraction, bounded page OCR, page-linked observations, authorized original retrieval and explicit expert assignment. See [Phase 6.5 review](PHASE6_5_REVIEW.md) for verification and limitations.

## Phase 6.6

Verified the synthetic multimodal workflow across separate application processes using isolated PostgreSQL. Added failure, concurrency and console checks. See [Phase 6.6 review](PHASE6_6_REVIEW.md) for measurements, EY PS2 gaps and Phase 7 readiness.

## Phase 7

Added a bounded LangGraph workflow over the existing modality, intelligence and
provider services. PostgreSQL remains authoritative, and the Streamlit console can
submit workflow events through the additive API route. See the
[gap analysis](PHASE7_GAP_ANALYSIS.md), [workflow design](../PRAMAAN_Codex_Implementation_Pack/docs/AI_WORKFLOW.md)
and [Phase 7 review](PHASE7_REVIEW.md) for verification and limitations.

## Phase 8

Added versioned evidence dossiers, immutable review records, scoped audit
references, HTML and PDF exports, and the HTTP-only review console. Added the
additive `0006_reports` migration and explicit submission and rework transitions.
See the [gap analysis](PHASE8_GAP_ANALYSIS.md) and
[Phase 8 review](PHASE8_REVIEW.md) for verification and remaining risks.

## Phase 9.2

Added the React and TypeScript frontend foundation, local design tokens,
responsive layouts, accessible shared controls and a development showcase.
The sign-in and assigned-task screens use synthetic fixtures only. The typed
API client and Supabase configuration are prepared for later integration.
See the [Phase 9.2 review](PHASE9_2_REVIEW.md) for test results, screenshots,
design assumptions and remaining integration work.

## Phase 9.3

Implemented the local React worker journey with typed synthetic workflow state, evidence review, confirmation, conflict resolution, dossier submission and rework. See the [Phase 9.3 review](PHASE9_3_REVIEW.md) for verification and mock-only limitations.

Completed same-tab mock session recovery and expanded mobile captures and responsive checks to 430 px. The preview uses synthetic data in session storage and clears it on sign-out. Live authentication, evidence processing and API integration remain pending.

## Phase 9.3.1

Added a responsive public landing page and isolated, resettable synthetic worker demo. The existing sign-in preview is available at /login. See the [Phase 9.3.1 review](PHASE9_3_1_REVIEW.md) for verification and limitations.

## Phase 9.4

Added local supervisor, expert and administrator workspaces with shared role-aware navigation, assignment, version-bound review and rework. The public demo remains isolated. See the [capability analysis](PHASE9_4_GAP_ANALYSIS.md) and [Phase 9.4 review](PHASE9_4_REVIEW.md) for tests, screenshots and integration gaps.

## Phase 6.8

Extended optional Future AGI metadata tracing to workflow nodes and verified sanitization, fallback metadata and failure isolation locally. Hosted verification remains pending confirmation of workspace billing eligibility. Export remains disabled. See the [Phase 6.8 review](PHASE6_8_REVIEW.md).

## Phase 6.8.1

Verified one synthetic hosted workflow on the owner-confirmed Free workspace. The Observe API returned eight matching spans after a single export. The root configuration remains disabled. See the [review](PHASE6_8_REVIEW.md) for billing evidence, measurements and limitations.

## Phase 8.2

Added synthetic task collection policies, field-bound evidence, scoped external processing, text filtering and retention review thresholds. Private originals and immutable history remain intact. See the [Phase 8.2 review](PHASE8_2_REVIEW.md) for verification and remaining risks.

## Phase 8.2.1

Closed ambiguous legacy collection and revalidated policy bindings before external processing. Verified privacy behavior on isolated local PostgreSQL across application processes and with offline provider and storage tests. Hosted Supabase verification remains blocked pending confirmation of the configured project and free allowance. See the [Phase 8.2.1 review](PHASE8_2_1_REVIEW.md).

## Phase 9.4.1

Split frontend routes and role workspaces, improved narrow-screen controls and
safe-area handling, and added production layout and loading checks. Initial
JavaScript fell to 91,693 gzip bytes. See the [Phase 9.4.1 review](PHASE9_4_1_REVIEW.md)
and [performance baseline](frontend/PERFORMANCE_BASELINE.md) for results and
remaining device verification.

## Phase 9.5

Completed live frontend integration and hosted development verification. The authorized 0006_reports migration passed isolated rehearsal and was applied to the confirmed project. Hosted privacy, cross-role dossier and rework checks passed with synthetic data and rollback-only database writes. See the [final review](PHASE9_5_REVIEW.md) and [capability inventory](PHASE9_5_GAP_ANALYSIS.md) for billing evidence, security advisories, test coverage and limitations. Phase 9.6 has not started.

## Phase 6.8.2 — Future AGI tracing and evaluation baseline

Extended metadata-only workflow tracing and added a reproducible [synthetic evaluation suite](FUTURE_AGI_EVALUATION_STRATEGY.md). Of 50 cases, 35 passed, one exposed an image-source request gap and 14 await inference. The [phase review](PHASE6_8_2_REVIEW.md) records the paired checklist comparison, local SDK verification and hosted allowance blocker. No new hosted operation was performed. Phase 9.6 has not started.

## Phase 6.8.3 — Evaluation-driven remediation

The [review](PHASE6_8_3_REVIEW.md) records image-source recovery, retry escalation and the versioned offline evaluation. All 36 executable cases passed, with 14 pending inference. Phase 9.6 remains unstarted.

## Phase 6.8.4 - Live inference and hosted validation

The [review](PHASE6_8_4_REVIEW.md) records partial completion. All 50 local dataset records were verified. One extraction smoke degraded without output, 11 cases are blocked and 3 remain pending. Hosted import and trace delivery remain unverified. Regression suites passed with opt-in skips. Phase 9.6 has not started.

## Optional local TrajectDB workflow tracing

Added opt-in embedded runtime tracing for session-scoped FastAPI/LangGraph
workflow spans and deterministic normalization, contradiction and rule checks.
The admin-only trace endpoint reads sanitized diagnostics; PostgreSQL/Supabase
remain authoritative. Local writes are bounded and best-effort. See the
[runtime tracing guide](TRAJECTDB_RUNTIME_TRACING.md) and [review](TRAJECTDB_RUNTIME_REVIEW.md).

## Local worker functionality and capture

Added the documented loopback-only synthetic workspace, explicit local mode
labels, reusable Phase 9.6 capture recovery, mock provider result labels, and a
revision-checked read-only task copilot. The local API uses memory persistence
and blocks outbound sockets. Full offline backend regression passed (270 passed,
27 opt-in/environment skips); frontend tests passed (40), local Playwright passed
(4 simulated browser device cases), with typecheck, lint and production build
passing. See [local run guide](LOCAL_WORKSPACE.md) and
[verification review](LOCAL_FUNCTIONALITY_REVIEW.md). No hosted or live inference
checks were run for this work.
