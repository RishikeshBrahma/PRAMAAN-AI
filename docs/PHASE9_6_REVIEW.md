# Phase 9.6 Mobile Multimodal Capture

## Implementation

The authenticated worker task now provides microphone capture, playback,
discard, camera/file selection, previews and explicit upload. Browser recordings
are converted to mono 16 kHz PCM WAV, with a 30-second limit. JPEG, PNG and PDF
are validated by type and size before upload. The backend remains authoritative.

Speech processing and extraction require separate consent. Image and PDF
analysis requests disallow external calls. Suggestions remain unconfirmed until
the worker records a source-linked observation. Existing confirmation and
correction endpoints enforce revision checks. The task screen displays backend
next actions and unresolved issues.

Uploaded evidence and committed observations are restored from the authorized
session on refresh. Unuploaded captures are held in memory and are lost on
refresh or sign-out. After an interrupted upload, retry the same file in the
open session to reuse the idempotency key. After expiry, sign in again and
inspect server evidence before retrying. Transcript lookup accepts an existing
transcript ID. No raw evidence or credentials are written to browser storage.

Public demo routes remain separate. Live AI remains disabled by default on
the backend. Backend privacy policy and role checks remain authoritative.
No migrations or hosted operations were performed.

## Verification

- TypeScript passed.
- ESLint passed with one React ref cleanup warning.
- Production build passed.
- Vitest passed 40 tests across 11 files on the final run.
- Chrome capture harness exercised local PDF preview and denied/unsupported
  microphone handling at 320px. Screenshot:
  [Capture preview](phase9_6/screenshots/capture-denied-320.png).
  This screenshot uses synthetic component data.
- Bundled Chromium, Firefox and WebKit were unavailable. The initial
  multi-browser run could not launch them. A system Chrome harness run produced
  the screenshot, but its process did not exit cleanly, so its final test status
  remains unconfirmed.

## Remaining verification

Physical microphone, camera, permission recovery and mobile Safari need
real-device checks. Firefox and WebKit need installed Playwright browsers.
Authenticated end-to-end capture with mocked backend responses and expiry
recovery still needs dedicated browser coverage. No hosted verification or
live inference was performed. Local processing availability depends on backend
configuration. Pending captures do not survive browser refresh.
