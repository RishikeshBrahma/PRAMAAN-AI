# Phase 9.5 capability and gap analysis

The [Phase 9.5 review](PHASE9_5_REVIEW.md) records hosted verification and the migration blocker. The [screen mapping](frontend/SCREEN_API_MAPPING.md) describes the UI and API boundaries. Paths below are relative to `/api/v1`.

| Action | Implemented capability or remaining gap |
| --- | --- |
| Sign in, refresh, sign out | Supabase Auth and backend-authoritative `GET /me` |
| Assigned tasks and sessions | `GET /work-orders/my`, `POST /work-orders/{order_id}/start`, `GET /sessions/{session_id}` |
| Evidence and observation review | Session text and evidence uploads, observations, confirmations, graph, next action, authorized original retrieval |
| Submission and dossier | Session report preview, submit, report revisions and authorized exports |
| Supervisor | Work orders, templates, worker and reviewer assignment; session inspection requires a known session ID |
| Expert | Review queue, report and version-bound review or rework |
| Administrator | Read-only templates, current profile, provider diagnostics and report-specific audit |
| Missing directory and order activity | No user directory, order-to-session lookup or order activity feed. Assignment accepts an authorized user UUID; session inspection accepts a known session UUID |
| Global audit and administration writes | No general audit listing or configuration write API |
| Hardware and AI | Physical capture and live inference remain disabled |

The backend owns permissions, validation, revisions and review decisions. Live routes never fall back to mock data. The public demo remains isolated.

The hosted project is at `0005_reviewer`. Report and review endpoints require the existing `0006_reports` migration. Applying it requires separate approval and renewed billing confirmation. See the review for the exact verification boundary.
