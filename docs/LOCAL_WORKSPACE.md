# Local PRAMAAN workspace

This launcher creates a process-local API with synthetic identities, memory
evidence storage, mock AI, deterministic validation, and no connection to root
`.env`. Its test guard blocks external sockets. State resets when the API stops.
It is for development only; it does not enable or replace production auth.

## Start

Terminal 1, from repository root:

```powershell
.venv\Scripts\python.exe -m evaluation.local_workspace
```

Terminal 2:

```powershell
Set-Location frontend
$env:VITE_DATA_MODE = 'local'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8011/api/v1'
npm run dev -- --host 127.0.0.1 --port 5189 --strictPort
```

Open `http://127.0.0.1:5189`. Choose a labeled synthetic role. The local token
is kept in memory; a role hint in tab session storage restores a fresh local
token after reload. Sign out clears query data and the hint. Synthetic identities
are not Supabase accounts. Do not use personal evidence.

The worker practice assignment supports typed evidence and locally generated
synthetic audio, photo, and PDF files. Speech and image adapters are scripted
mock fixtures; document text extraction and validation run locally. Candidate
values remain unconfirmed and source linked. The separate synthetic submitted
dossier appears in the expert queue for review/rework/resubmission. Supervisor
can view the seeded work orders. Administrator access is read only.

The task copilot answers a fixed set of checklist questions using the current
authorized session. It makes no model calls and cannot mutate task state. Ask
unsupported questions to the assigned supervisor or expert. Live Supabase,
external inference, Future AGI and TrajectDB are disabled in this launcher.

## Capture and troubleshooting

The browser must permit loopback capture. The microphone records only after a
button press, has a 30 second cap, and converts the captured sample to mono 16 kHz
PCM WAV. The camera preview and photo use simulated Playwright devices during
automated verification. These checks do not prove physical device behavior.
If permission is denied, dismissed, no device exists, or capture is unsupported,
use a selected synthetic file or typed evidence. Discard and cancel remove the
pending in-memory capture. Refresh and sign-out also discard unuploaded media.

On task upload, backend acceptance is shown separately. On network interruption,
retry the same operation without changing file or selected field to preserve its
idempotency key. After a revision conflict, inspect the refreshed task state.

## Verify

```powershell
# From repository root; launcher and tests use memory only and block external sockets.
.venv\Scripts\python.exe -m pytest backend/tests -q -p evaluation.offline_guard

Set-Location frontend
npm run typecheck
npm run lint
npm test
npm run build
npx playwright test -c playwright.local.config.ts
```

Playwright requires Terminal 1 and Terminal 2 to remain running. Its camera and
microphone are browser simulated devices. It tests role boundaries, worker
session restoration, demo separation, audio encoding/discard, camera preview,
retake, denial and cancellation. It does not test physical hardware or hosted
Supabase.
