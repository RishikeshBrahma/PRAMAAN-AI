# Screen implementation plan

Use React, TypeScript, Vite and Tailwind CSS when frontend implementation is
authorized. No dependencies or application code are added by this handoff.
Start with the shared tokens and accessible components, then implement the
following screens against the existing API. Paths below use the `/api/v1` prefix.
Local actions change view state only. Never treat synthetic IDs or values as
production data.

## Worker screens

| Screen | Controls and integration |
| --- | --- |
| Sign in | Email/password submit through Supabase Auth; GET /me after sign-in. Language is local preference. |
| Your tasks | Active/submitted tabs filter GET /work-orders/my. Resume opens POST /work-orders/{order_id}/start. View submitted needs the session ID and GET /sessions/{session_id}/reports. |
| Task details | Read template from GET /templates and session from start/resume. Back returns to tasks. |
| Guided task | GET /sessions/{session_id} and /next-action drive progress and guidance. Push to talk, typed note, photo and document open capture views. Review checklist reads /observations. |
| Capture evidence | Preview locally. Retake or cancel locally. Confirm uploads through POST /sessions/{session_id}/evidence with modality and file. |
| Confirm observation | Show source and candidate from extraction. Record an unrecorded candidate through POST /sessions/{session_id}/observations, then POST /sessions/{session_id}/confirmations with its revision. Avoid recording candidates twice when analysis already recorded them. Correct value uses the confirmation correction schema. |
| Resolve conflict | GET /sessions/{session_id}/observations and /evidence-graph. Recapture opens capture; confirm with evidence using the existing confirmation flow. Escalate uses /workflow with kind escalate and expected revision. |
| Review dossier | GET /sessions/{session_id}/reports/preview. Submit via POST /sessions/{session_id}/submit with expected revision and explicit action. |
| Submission result | Show returned dossier revision and status. Return to tasks locally. |
| Submitted tasks | Filter assigned orders by status. View submission through session report history when session ID is available. |

## Worker state studies

| State or control | Handling |
| --- | --- |
| Recording, finish, cancel | Browser microphone and local recording; upload only on consent. Transcribe through POST /sessions/{session_id}/speech/transcriptions/{audio_id}. |
| Processing audio, view candidate | POST /sessions/{session_id}/speech/extract after transcription; show pending and failure states. |
| Unclear number, record again | Local recapture. Never accept an uncertain value automatically. |
| Microphone denied, retry | Browser permissions; offer typed note. |
| Language, apply | Local locale and speech options. No backend preference endpoint identified. |
| Typed note, save | POST /sessions/{session_id}/text then /text/extract when requested. |
| Checklist, resume | GET /sessions/{session_id} and /observations; use backend progress. |
| Camera denied, choose photo | Browser camera permission or file picker. |
| Blurred photo, unreadable text | GET /sessions/{session_id}/images/{image_id}/quality; POST /images/{image_id}/analyze. Offer recapture or typed note. |
| Document upload, processing | Upload evidence then POST /sessions/{session_id}/documents/{document_id}/analyze. GET /documents/{document_id}/status. |
| Unreadable page, upload failed | Retain local file for explicit retry. Upload a new source or enter a note. |
| Recapture width, verify new source | Upload and analyze new evidence, then record and confirm the supported observation. |
| Correct value, save correction | POST /sessions/{session_id}/confirmations with decision correct and expected observation revision. |
| Stale observation | Reload /observations and require renewed confirmation. |
| Escalation, unresolved dossier | POST /sessions/{session_id}/workflow with kind escalate. Permit unresolved submission only under backend rules. |
| Provider unavailable | Preserve evidence and show retry or typed fallback. No fabricated extraction. |
| Paused session | Workflow interrupt/resume where supported, then reload session. |
| Connection lost | Retain unsaved local input, retry the same idempotent mutation when appropriate. |
| Sign in expired | Refresh through Supabase Auth or sign in again. |
| Empty tasks, tasks error | GET /work-orders/my on refresh. Distinguish empty response and failure. |
| 360/430 width studies, accessibility study | Same guided task data and actions. Test reflow and 200% text. |

## Supervisor screens

| Screen | Controls and integration |
| --- | --- |
| Work orders | GET /work-orders. Search and status filter locally over returned results. Create opens form; Open selects an order. Counts derive from loaded data. |
| Create work order | GET /templates. Enter site and required priority, then POST /work-orders. Cancel locally. The visible form omits priority and needs a design decision. |
| Assign worker | POST /work-orders/{order_id}/assign. Worker ID must come from an authorized source. Back is local. |
| Order detail | Select from GET /work-orders. Open dossier requires a session/report reference. Session progress and issues use GET /sessions/{session_id}. |
| Assignment failed | Preserve created order ID and retry assignment on that order. Do not create a second order. |

## Expert screens

| Screen | Controls and integration |
| --- | --- |
| Review queue | GET /reviews/queue. Search and status filtering apply to returned reports. Open a report with GET /reports/{report_id}. |
| Review workspace | Report observations and snapshot provide source links and conflicts. GET /sessions/{session_id}/evidence/{evidence_id}/original for authorized source inspection. |
| Record review | POST /reports/{report_id}/review with outcome reviewed, remarks and expected report/session revisions. Cancel locally. |
| Request rework | Same review endpoint with outcome rework_requested and source-linked remarks. |
| Original audio | Authorized original evidence endpoint; transcript endpoint when its transcript ID is known. Playback is local. Timestamp only when provided. |
| Evidence history | Report observations, supersedes links and graph edges. Back returns to review. |
| Review saved | Confirm successful review response and reload queue. |
| Escalate review | Same review endpoint with outcome escalated and remarks. |
| Report changed | Refresh GET /reports/{report_id}; stale submission returns conflict. Do not silently resubmit. |
| Tablet review | Same report and source controls, stacked layout. |
| Navigation menu | Local role-aware navigation and close action. |

## Implementation sequence

1. Establish Vite/TypeScript, Tailwind tokens, typography, accessible shell and
   shared controls. Compare mobile and desktop shell with references.
2. Connect authentication and role-aware navigation. Build worker task views,
   capture, confirmation, conflict and submission states.
3. Build supervisor creation and assignment with partial-success recovery.
4. Build expert queue, source inspection, review, rework and escalation.
5. Verify loading, empty, disabled, permission, stale revision and offline states.
   Test 360/390/430, 768 and 1440 px, keyboard, screen reader and 200% text.
6. Compare screenshots against the supplied references and resolve missing assets
   and design uncertainties before signoff.

## Integration gaps

- No user directory route was found for assignment selection. Obtain authorized
  IDs through an agreed source before building a picker.
- No dedicated order activity history endpoint was found. Dossier audit is
  available through GET /reports/{report_id}/audit with its own scope.
- Assigning an expert is required before dossier submission. The supervisor
  screens do not show a reviewer picker. Use POST
  /work-orders/{order_id}/reviewer once an authorized reviewer ID is available.
- The expert queue contains awaiting reviews. A general reviewed-report search
  or global submission history route was not found.
- Some display IDs such as WO-1042 and EV-019 are synthetic labels. API IDs
  are UUIDs. Agree on a display-label policy.
- Device capture, local previews, navigation, language preferences and visual
  state transitions require client behavior. No offline sync service is specified.
- Confirm how the worker retrieves a session ID for submitted orders without
  starting a new session. Confirm timestamp availability in source locators.
- Review escalation resolution and production task pack content remain open.

## Shared interaction states

The account control needs a sign-out action through Supabase Auth. Its menu
contents are unspecified. Language selection and navigation are local.
Provide visible hover, focus, disabled and working button states, and associate
field errors with labels. Use explicit text for status badges. Guard duplicate
mutations while requests are pending and reuse idempotency keys for retries.
Keep the previous valid view available during recoverable errors. Search and
filter only the authorized records returned by the API.

## Phase 9.3 worker preview

The worker views use the existing contract types with an offline adapter. The list, task details, guided checklist, capture review, confirmation, conflict resolution, dossier preview, submission and rework screens share one in-memory workflow state. The preview conditions exercise recoverable states. The [Phase 9.3 review](../PHASE9_3_REVIEW.md) records verification and remaining integration work.

Live API mapping remains as above. The mock adapter supplies synthetic recommendations and status changes. Local file selection, transcript editing, dialogs and navigation stay in the browser. Hardware capture, live extraction, original retrieval and durable sessions remain disconnected.
