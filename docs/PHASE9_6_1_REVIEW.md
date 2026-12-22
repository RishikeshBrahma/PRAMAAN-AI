# Phase 9.6.1 Authenticated Mobile Capture QA

## Results

| Check | Result |
|---|---|
| TypeScript | Passed |
| ESLint | Passed, no warnings |
| Production build | Passed |
| Vitest | 40 passed across 11 files |
| Playwright system Chrome | 5 passed, clean exit |

The React ref cleanup warning was resolved by capturing the ref objects in
the effect. The test harness uses a local synthetic Supabase auth response and
mock FastAPI responses. No real credentials, AI calls or hosted writes were used.

## Browser coverage

Chrome covered microphone recording with a fake device, playback, denied
permission fallback, camera file selection and upload, PDF preview, interrupted
upload with the same idempotency key, observation confirmation and correction,
expired session sign-out and reauthentication, and public demo API isolation.
Layout widths of 320, 390 and 430 px were checked.

[Worker capture at 430px](phase9_6_1/screenshots/worker-capture-430.png) shows
the authenticated screen using synthetic data.

The initial Windows Playwright web-server harness hung during teardown.
The wrapper starts Vite directly as a child process and stops that specific
process in a finally block. Its final run exited successfully.

From the repository root run

~~~powershell
.\frontend\run-capture-qa.ps1
~~~

Bundled Chromium, Firefox and WebKit executables were unavailable in this
environment. Firefox and WebKit coverage remains unverified. The wrapper
requires installed system Chrome.

## Physical checks remaining

Verify microphone permissions and playback on actual Android and iOS devices,
camera focus and orientation, interrupted uploads on slow networks, and
screen-reader navigation. Synthetic browser tests do not establish physical
hardware quality or hosted integration behavior.
