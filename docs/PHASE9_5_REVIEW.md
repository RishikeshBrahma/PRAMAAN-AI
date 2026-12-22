# Phase 9.5 review

## Status

The live frontend integration is implemented and verified against a disposable local PostgreSQL database. Hosted authentication and private evidence checks passed. Hosted end-to-end completion is **blocked** because the development project is at `0005_reviewer` and lacks the `reports` and `expert_reviews` tables required by `0006_reports`. No hosted migration was approved or applied.

## Owner-confirmed billing evidence

The owner confirmed Hacktivators / PRAMAAN-AI, project `rzzsmrstfoeeygolwnvy`, eu-west-1, Free Plan, billing cycle 22 November–22 December 2026. The organization-wide All projects dashboard showed no exceeded quota and no current overage billing. The separate invoice/current-charges page was not verified.

| Resource | Used | Allowance | Remaining |
| --- | ---: | ---: | ---: |
| Database | 0.028 GB | 0.5 GB | 0.472 GB |
| Egress | 0.002 GB | 5 GB | 4.998 GB |
| Cached egress | 0 GB | 5 GB | 5 GB |
| Storage | 0 GB | 1 GB | 1 GB |
| Monthly active users | 7 | 50,000 | 49,993 |
| Log ingestion | 0.001 GB | 1 GB | 0.999 GB |
| Edge Function invocations | 0 | 500,000 | 500,000 |
| Realtime messages | 0 | 2,000,000 | 2,000,000 |

These are owner-provided dashboard snapshots, not independently measured usage or a guarantee of future billing. Reconfirm allowance and billing restrictions for the next cycle before hosted tests. The hosted verification utilities stop at 00:00 UTC on 22 December until reconfirmed. The unrelated connected MCP account was not used as authority.

## Checkpoints

| Checkpoint | Result |
| --- | --- |
| A | Local URL, issuer, JWKS and PostgreSQL pooler references matched the confirmed project. TLS required. Hosted read-only SELECT 1 passed. Six existing development identities signed in and passed JWT and /me role checks. Anonymous/invalid tokens returned 401, worker admin access returned 403, local sign-outs returned 204. An isolated real token refresh and /me check passed. Hosted readiness and private bucket checks passed before the readiness fix described below. |
| B | Worker UI connects to authorized task, session, evidence, observation, confirmation and dossier endpoints. Hosted task start passed inside a rolled-back transaction. Hosted preview failed because the dossier tables are missing. Local production-browser workflow passed including synthetic PDF rejection/upload, confirmation and session reload. |
| C | Supervisor creation and worker/reviewer assignment passed in the hosted rollback transaction. Full supervisor inspection, expert review/rework and administrator read-only views passed against local PostgreSQL. Hosted review remains blocked by the missing migration. |
| D | Hosted private text object upload and authorized retrieval passed. Cross-worker and other-supervisor access returned 404, anonymous access 401, supervisor writes 403, assigned expert read succeeded. Public and direct cross-user storage access were denied. Sensitive text and unknown fields returned 422. Replay returned the same evidence ID. Private schema had no anon/authenticated table grants. The test transaction rolled back and its exact temporary object was deleted. Signed URLs are not issued by this application. This privacy check preceded the connected browser test and was not repeated after the migration blocker. |
| E | The production-built local UI passed cross-role assignment, submission, expert rework, worker correction and second submission, expert review, supervisor session inspection, admin diagnostics/audit and worker route denial. Hosted cross-role completion remains blocked. |

Hosted workflow attempts used synthetic records inside an outer transaction and rolled back. No database migration, destructive hosted operation, new account, live inference or hosted telemetry was performed. Hosted browser sign-in exposed a future issued-at timestamp; the verifier now permits up to 30 seconds of issued-at skew while preserving strict expiry, not-before, signature, issuer, audience and role checks.

## Implementation

Live mode uses Supabase sessions and backend-authoritative /me profiles. User-scoped query caches are cleared on sign-out and account changes. Authenticated routes never fall back to fixtures. Worker and management views use existing endpoints, bounded requests, explicit retries and idempotency keys. Superseded observations are labeled historical and cannot be edited from the current finding controls. Expert review binds the dossier and session revisions and can reference evidence or observations.

Only public Supabase configuration is stored in the ignored `frontend/.env.local`. Its default mode remains mock. Vite exposes an allowlist and removes live configuration from mock builds. No service-role or database credentials are included in the frontend.

Readiness now checks that required ORM tables exist, so the missing hosted report tables will cause readiness to fail on the next check. Existing PostgreSQL test fixtures were updated to use registered synthetic task policies. These changes do not alter authoritative privacy rules.

The backend lacks a user directory, order activity feed and order-to-session lookup. Authorized UUIDs can be entered for assignments and session inspection. System-wide audit browsing and administrative writes remain unavailable. Physical capture and live AI processing remain disabled.

## Verification

| Check | Result |
| --- | --- |
| Backend regression with isolated PostgreSQL | 212 passed, 15 skipped, one LangGraph deprecation warning |
| Local PostgreSQL dossier/restart verification | Passed across two processes, two versions, reviewed PDF generated |
| Frontend typecheck, ESLint, production build | Passed |
| Vitest | 38 passed across 10 files |
| Playwright | 38 mock journey tests passed in Chromium; 54 responsive tests passed across Chromium, Firefox and WebKit |
| Local production UI + PostgreSQL | Passed with fake Supabase Auth and real FastAPI/PostgreSQL; tested PDF upload, cross-role review/rework, session restoration, admin reads and role denial |
| Responsive local UI | Worker checked at 320–1920 px across 13 widths, including inner scroll container overflow |
| Hosted privacy | Passed as described above |
| Hosted full workflow | Blocked by missing `0006_reports` |

The local screenshots in [phase9_5_screenshots](frontend/phase9_5_screenshots/) use synthetic identities and a disposable database. They do not establish hosted completion. Browser emulation does not establish physical-device accessibility.

The synthetic live production build transferred 91,903 gzip bytes for initial JavaScript. Three Chromium lab runs had median local load 34.9 ms and LCP 88 ms. Under 4× CPU throttling and 150 ms latency / 200 Kbit/s download, median load was 4,393 ms and LCP 4,664 ms. These landing-page lab measurements exclude hosted API latency. Hosted verification requests in the rollback harness sometimes took 5–15 seconds, including serialization and queueing, so they are not representative production latency measurements. Upstream Zod build annotation and LangGraph deprecation warnings remain.

## Remaining approval and verification

Review and explicitly approve applying the existing `0006_reports` migration to the confirmed development project. It creates immutable dossier/review tables, enables RLS and revokes client grants. No hosted migration was applied here. After approval and renewed billing confirmation, verify the schema, repeat hosted privacy and complete the hosted cross-role workflow. Confirm dashboard billing status if the cycle changes or restrictions appear. Phase 9.6 has not started.
