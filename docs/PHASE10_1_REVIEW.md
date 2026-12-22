# Phase 10.1 Browser Verification

## Release decision

Browser release readiness remains blocked. The local Chrome run was interrupted
by automatic approval review after it reported attempted HTTPS telemetry to
dc.services.visualstudio.com with an unknown payload. No exception was requested
and browser execution was stopped. No completed suite result is claimed.

## Diagnosis

The earlier Phase 10 run was interrupted during result collection. Its final
report is absent, so the evidence does not establish a browser harness exit hang.
The current run launched successfully, progressed through the worker,
assignment, rework and responsive-layout tests, and saved screenshots.
Automatic review then rejected result collection because of external telemetry.
The saved evidence contains no final JSON report or completed last-run record.
Progress lines identify started tests and do not prove successful completion.

A source scan of frontend/src and frontend/tests found no reference to
visualstudio.com, applicationinsights or telemetry. The origin, payload and
delivery of the reported traffic remain unverified. It cannot be attributed to
application code or dismissed as harmless with the available evidence.

The existing PowerShell wrappers own Vite and use finally blocks to stop it.
After interruption, no listeners remained on their local ports 5175 and 5176.
This establishes cleanup for this observation, not for every interruption mode.

## Changes and checks

- Added 320 px to existing supervisor layout checks, alongside 390 and 430 px.
- Added local-only browser request routing to worker, management and capture
  tests. It protects page requests, but is not an OS-level network boundary.
- Retained existing synthetic capture, permission-denial, upload retry,
  idempotency, correction, session expiry and reauthentication assertions.
- Made capture screenshots use the supplied output directory and prepared
  captures at 320, 390 and 430 px without overwriting historical screenshots.
- Enabled JSON reporting in the two existing local wrappers.
- TypeScript and focused ESLint checks passed after these test changes.
- No production defect was confirmed and no product code was changed.

## Coverage and evidence

| Check | Current result |
|---|---|
| Worker, supervisor and expert browser journeys | Started, final suite result unavailable |
| Management widths 320, 390 and 430 px | Included in attempted suite, completion unverified |
| Microphone recording, playback and denied permission | Existing tests inspected, rerun blocked |
| Camera file upload and PDF preview link | Existing tests inspected, rerun blocked |
| Interrupted upload with stable idempotency key | Existing test inspected, rerun blocked |
| Session expiry, reauthentication and correction | Existing test inspected, rerun blocked |
| Public demo isolation | Existing test inspected, completion unverified |
| Firefox and WebKit | Skipped, configured Playwright executables absent |
| System Chrome | Available and launched |
| TypeScript and focused ESLint | Passed |

No browsers or dependencies were downloaded. Browser screenshots use the
synthetic UI store. The capture suite uses the authenticated UI with local
intercepted APIs and synthetic tokens. These are distinct fixtures and do not
establish deployed backend authorization correctness.

Representative captures saved during the partial run include
[worker guidance](phase10_1/screenshots/worker-guidance-390.png),
[synthetic speech](phase10_1/screenshots/worker-speech-390.png),
[supervisor overview](phase10_1/screenshots/01-supervisor-overview-390.png)
and [assignment](phase10_1/screenshots/16-order-assignment-390.png).
The worker screenshot was visually inspected at 390 px. Expert screenshots
and new capture-suite screenshots were not produced before the stop.

## Release readiness checklist

- [x] Preserve synthetic fixtures and historical evaluation receipts.
- [x] Keep live AI, paid execution and hosted application operations unused.
- [x] Preserve application authentication and privacy policies.
- [x] Verify changed test files with TypeScript and ESLint.
- [x] Record partial screenshots and the exact execution blocker.
- [ ] Identify and disable the execution environment's reported telemetry.
- [ ] Complete both Chrome suites and retain their final JSON reports.
- [ ] Complete capture checks and screenshots at 320, 390 and 430 px.
- [ ] Verify expert journey completion in the final report.
- [ ] Test Firefox and WebKit when approved local executables are available.
- [ ] Check physical-device camera capture, microphone permissions and playback.
- [ ] Verify valid PDF rendering. The existing synthetic PDF test checks its
      preview link, not the rendering of a complete PDF document.

After the environment blocker is resolved, the existing wrappers can be run
from the project root. Use a new receipt directory for each attempt.

```powershell
$env:PLAYWRIGHT_JSON_OUTPUT_NAME = '../docs/phase10_1/retry/competition-results.json'
.\frontend\run-competition-qa.ps1 -ScreenshotDirectory '../docs/phase10_1/retry/screenshots'
$env:PLAYWRIGHT_JSON_OUTPUT_NAME = '../docs/phase10_1/retry/capture-results.json'
$env:PLAYWRIGHT_SCREENSHOT_DIR = '../docs/phase10_1/retry/screenshots'
.\frontend\run-capture-qa.ps1
```

No hosted writes, inference calls, migrations or paid requests were intentionally
performed. The reported telemetry prevents an unconditional zero-egress claim.
Phase 10.1 ends with partial verification and a blocked release decision.
