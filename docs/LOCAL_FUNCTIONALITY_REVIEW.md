# Local functionality, capture and task copilot

## Baseline (before changes)

Branch: `feature/trajectdb-track4`; working tree was clean. No commits or hosted
operations are part of this task.

Root configuration uses `AI_MODE=mock`, PostgreSQL persistence and Supabase auth.
Paid inference, FreeModel and Future AGI are disabled. Credentials were inspected
only for presence. Normal `app.main:app` startup is therefore **not** a guaranteed
offline launcher. Frontend configuration selects `VITE_DATA_MODE=mock`.

The default `/login` → worker preview uses browser fixtures. Its capture screen
explicitly says hardware, transcription, extraction and upload are disconnected.
The separate API worker already includes Phase 9.6 `MobileCapture`, speech and
media review. That route requires Supabase sign-in; there is no supported local
backend login. The in-memory backend starts with no orders/reports, so an expert
queue cannot demonstrate review without seeded submissions. No chat API exists.

Capture audit: microphone permission pending/cancel and conversion share ambiguous
state; repeated start is possible while permission is pending; discard does not
stop a recording. Camera uses a native file chooser only. Upload retry keys are
retained while the same file/field selection is active. Evidence and report APIs
already enforce roles, immutable corrections and submission revisions.

Baseline browser started at loopback port 5188 with external requests blocked.
Initial screenshot caught the lazy loading state, so it is not visual verification
of a completed screen. Further browser results are recorded below after testing.

## Changes

- Added a loopback-only in-memory workspace, distinct `VITE_DATA_MODE=local`,
  synthetic role token broker, mock provider registrations, and clearly labeled
  seeded worker/supervisor/expert/admin states. Public demo remains isolated.
- Reused the Phase 9.6 capture component; added cancellable permission state,
  explicit camera stream preview and capture, correct 30-second clipping, playback,
  discard, re-record/retake, file fallback and precise permission/no-device errors.
  Capture format/size validation and idempotent backend upload remain in place.
- Added mock/scripted vs backend-accepted labels and source-linked candidate review
  routing. There is no claim that the scripted values came from live inference.
- Added `POST /sessions/{session_id}/copilot`, a typed, read-only, revision-checked
  backend endpoint. It only answers enumerated task guidance from the caller’s
  authorized checklist/session; unknown requests go to a human. It performs no
  model calls, writes no task state, and returns scoped source references. No
  database change or migration was needed.
- Documented local startup and recovery in `docs/LOCAL_WORKSPACE.md`.

## Verification

- Full backend offline suite: **270 passed, 27 skipped**. The pytest plugin blocks
  external sockets. Skips include opt-in PostgreSQL/Tesseract/native TrajectDB and
  unavailable optional Future AGI instrumentation packages.
- Focused capture, privacy/provider and API contract checks: **62 passed, 2 skipped**.
- Frontend Vitest: **40 passed in 11 files**. TypeScript and ESLint passed.
- Production build passed. Entry JS: **286.28 kB (91.79 kB gzip)**; route chunks
  are lazy loaded. Two upstream Zod annotation warnings remain.
- Chromium local workspace Playwright: **4 passed**. It exercised role boundaries,
  public demo separation, API session restore, simulated 16 kHz mono WAV header,
  discard without upload, camera preview/photo/retake, denied permission and a
  pending permission cancellation. This is simulated browser device coverage.
- Worker, supervisor and expert were inspected in the loopback browser. Expert
  queue had one seeded synthetic dossier, and backend regression covered the
  existing immutable review/rework/resubmission workflow.

No production server, physical camera/microphone, hosted Supabase, live model,
Future AGI, hosted telemetry, migration or deployment was used. The local API has
no durability across restart. The synthetic launcher token endpoint and mock role
selection are strictly development conveniences; production must use Supabase
sessions and backend profiles. Copilot question coverage is intentionally limited
to explicit prompts and a bounded no-model response; no general conversational
understanding is claimed. Screen-reader, physical-device and language expansion
checks remain open. The normal browser-only preview still has its original
explicit hardware/service disconnected state; users should use the documented
backend-connected local mode to exercise capture. Evidence source IDs in this
workspace are synthetic.
