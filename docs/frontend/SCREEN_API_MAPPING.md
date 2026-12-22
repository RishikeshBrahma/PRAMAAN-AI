# Screen to API mapping

## Backend capability inventory

The manual exports identify visible actions. The table inventories implemented
routes. Screen-specific mappings and local-only interactions are listed in
[the implementation plan](IMPLEMENTATION_PLAN.md).

All paths are relative to `/api/v1`. Use
[OpenAPI](../../PRAMAAN_Codex_Implementation_Pack/contracts/openapi.yaml)
for payloads and response schemas. The backend enforces roles and assignments.

| UI action | Implemented endpoint |
| --- | --- |
| Service status | GET /health, GET /ready (implemented, absent from checked-in OpenAPI) |
| Resolve signed-in profile | GET /me |
| Browse task templates | GET /templates |
| Supervisor list or create work | GET /work-orders, POST /work-orders |
| Assign worker or expert | POST /work-orders/{order_id}/assign, POST /work-orders/{order_id}/reviewer |
| Worker or expert assigned work | GET /work-orders/my |
| Start or resume session | POST /work-orders/{order_id}/start, GET /sessions/{session_id} |
| Upload audio, image or PDF | POST /sessions/{session_id}/evidence (multipart) |
| Enter text evidence | POST /sessions/{session_id}/text |
| Inspect evidence metadata | GET /sessions/{session_id}/evidence/{evidence_id} |
| Inspect authorized original | GET /sessions/{session_id}/evidence/{evidence_id}/original |
| Inspect image quality or analyze | GET /sessions/{session_id}/images/{image_id}/quality, POST /sessions/{session_id}/images/{image_id}/analyze |
| Inspect PDF status or original | GET /sessions/{session_id}/documents/{document_id}/status, GET /sessions/{session_id}/documents/{document_id}/original |
| Analyze PDF | POST /sessions/{session_id}/documents/{document_id}/analyze |
| Transcribe or retrieve transcript | POST /sessions/{session_id}/speech/transcriptions/{audio_id}, GET /sessions/{session_id}/speech/transcripts/{transcript_id} |
| Extract speech or text suggestions | POST /sessions/{session_id}/speech/extract, POST /sessions/{session_id}/text/extract |
| Request speech synthesis | POST /sessions/{session_id}/speech/synthesize |
| Inspect observations and graph | GET /sessions/{session_id}/observations, GET /sessions/{session_id}/evidence-graph |
| Record or confirm a finding | POST /sessions/{session_id}/observations, POST /sessions/{session_id}/confirmations |
| Inspect recommended action | GET /sessions/{session_id}/next-action |
| Run bounded workflow event | POST /sessions/{session_id}/workflow |
| Preview and submit dossier | GET /sessions/{session_id}/reports/preview, POST /sessions/{session_id}/submit |
| List dossier revisions | GET /sessions/{session_id}/reports |
| Expert queue and review | GET /reviews/queue, POST /reports/{report_id}/review |
| View dossier and audit | GET /reports/{report_id}, GET /reports/{report_id}/audit |
| Export dossier | GET /reports/{report_id}/html, GET /reports/{report_id}/pdf |
| Admin diagnostics | GET /provider-diagnostics |

Supabase Auth handles sign-in and token refresh outside the FastAPI API.
Send the user access token as a Bearer token. Application roles come from
server-side profiles. Do not put service keys in the browser.

Use Idempotency-Key on operations that require it and retain the same key
for retries of the same payload. Review and submission require revision checks.
Show conflicts and refresh state on 409. Display provider failure and consent
states without inventing results. Workflow commands use the existing discriminated
request schema. The backend owns validation and recommendations.

## Coverage and gaps

The manual exports lack node IDs and interactive prototype data. Screen mappings
are based on visible labels and require validation against actual payloads.
The implemented readiness route is absent from the checked-in contract.
Confirm the contract with the backend owner before relying on it in the client.
No dedicated worker directory or expert directory listing is exposed in the
routes inspected, so assignment pickers need an approved source of IDs.
Do not invent endpoints for registration, account administration or autonomous
approval. Supabase login configuration and any additional screen actions need
separate verification against the deployed environment.

## Phase 9.3 worker implementation

The implemented screens use local synthetic responses. The endpoint mapping above describes the intended future integration and is not active in this phase. The current dossier preview is a view of the mock task state. A prior immutable dossier and authorized originals require the report and evidence endpoints. Review the [Phase 9.3 report](../PHASE9_3_REVIEW.md) before enabling live integration.

Mock task revisions, synthetic notes, source labels and filenames are retained in tab-scoped session storage for reload recovery. Sign-out clears them. Binary files and credentials are never stored. The local sign-in marker provides no security and must be replaced by verified Supabase sessions for production. All API calls, authorization, source retrieval and server-owned revision checks remain pending integration.

## Public routes

| Route | Behavior |
| --- | --- |
| / | Public product overview and navigation |
| /demo | Public synthetic worker task list |
| /demo/tasks/:id/:view | Isolated, in-memory worker journey |
| /login | Existing local sign-in preview |
| /tasks and /tasks/:id/:view | Signed-in mock worker journey |

The public demo never sets the sign-in marker or reads or writes the signed-in task store. Reset clears only public demo state. Production authentication and backend authorization remain future integration work.

## Phase 9.4 management preview

| Screen | Backend capability | Current behavior |
| --- | --- | --- |
| Supervisor overview and orders | GET /work-orders | Derived metrics, search and status filters on local records |
| Create and assign | POST /work-orders, POST /work-orders/{order_id}/assign, POST /work-orders/{order_id}/reviewer | Local synthetic worker and independent expert; directory APIs are unavailable |
| Order detail | GET /sessions/{session_id}, observations, next-action, report revisions | Shared local progress, blockers and version links |
| Expert queue and dossiers | GET /reviews/queue, GET /reports/{report_id} | Assigned synthetic versions and source references |
| Review and rework | POST /reports/{report_id}/review | Version-bound local decisions; no professional certification |
| Report export | GET /reports/{report_id}/html and /pdf | Synthetic HTML download; PDF requires backend |
| Templates | GET /templates | Read-only fields, required fields and rules |
| Roles and users | GET /me for the current profile | Synthetic profiles only; directory and editing unavailable |
| Provider health | GET /provider-diagnostics | Read-only mock policy; no live health requests |
| Audit visibility | GET /reports/{report_id}/audit | Local review history only; system-wide listing unavailable |

Routes under `/manage/supervisor`, `/manage/expert` and `/manage/admin` require the matching preview role. Live authorization remains the backend's responsibility. See the [Phase 9.4 review](../PHASE9_4_REVIEW.md).

## Phase 9.5 live integration

Live mode connects the worker and management actions above to the existing backend. Roles come from `GET /me`; authorization remains enforced on each API request. Session inspection requires a known session ID because no order-to-session lookup is available. Assignment accepts a user UUID because no user directory is available. Global audit and administrative writes remain unavailable.

Authenticated routes never fall back to synthetic fixtures. Public demo state remains isolated. Hosted report and review verification is blocked by the unapplied `0006_reports` migration. See the [review](../PHASE9_5_REVIEW.md) and [live integration guide](LIVE_API_INTEGRATION.md).
