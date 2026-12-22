# Phase 9.7 End-to-End Competition Demonstration

## Outcome

The local synthetic API scenario completes assignment, multimodal evidence
review, correction and confirmation, dossier submission, expert rework,
version 2 submission and final review. A separate unresolved assignment
exercises outside-authority escalation. The task uses the existing simulated
rectangle pack and makes no claim about official EY task rules.

See the [repeatable demo guide](PHASE9_7_DEMO_GUIDE.md) and
[measured receipt](../evaluation/phase97-results.json).

## Evidence and boundaries

The API runner uses actual FastAPI authorization and workflow endpoints with
in-memory persistence and injected mock adapters. The Hindi-English transcript
is a scripted fixture paired with a generated WAV signal. Speech recognition
and image OCR accuracy were not measured. The blurred image was classified
poor. The scenario verifies missing fields, contradictions, concurrent
idempotency and immutable report history. The expert requests rework and
the worker records a revision before the next report is reviewed.

The browser preview uses its existing isolated synthetic UI store. It is
separate from the in-process API state. Its screenshots demonstrate presentation
and navigation, not a connected hosted deployment.

## Measurements

The saved run took 2819.24 ms end to end. The scenario's 76 measured API
requests had median 13.22 ms and p95 43.25 ms. These are local test-client
measurements and include test overhead. The scenario recorded 3 mock provider
attempts, 4/4 extraction checks, 5/5 mandatory checks, and 2 true positive,
3 true negative, zero false positive or false negative contradiction checks.
The dossier finished with 2 versions and reviewed outcome.

## Verification

| Check | Result |
|---|---|
| Backend regression | 256 passed, 14 skipped, 2 warnings |
| TypeScript | Passed |
| ESLint | Passed |
| Production build | Passed |
| Vitest | 40 passed |
| Playwright system Chrome | 10 passed |

Backend skips cover opt-in local OCR, PostgreSQL, hosted storage and optional
telemetry integrations. No hosted checks or migrations were performed.
Browser coverage uses Chrome only. Management layouts were checked at
360, 390, 430, 768, 1024 and 1440 px.

## Mobile screenshots

- [Worker guidance](phase9_7/screenshots/worker-guidance-390.png)
- [Synthetic speech preview](phase9_7/screenshots/worker-speech-390.png)
- [Supervisor assignment](phase9_7/screenshots/16-order-assignment-390.png)
- [Expert rework](phase9_7/screenshots/17-expert-rework-390.png)
- [Dossier audit](phase9_7/screenshots/18-dossier-audit-390.png)

## Limitations

Firefox, WebKit and physical mobile camera, microphone, permissions and
screen-reader checks remain unverified. Live inference, hosted persistence,
billing and deployment performance were not tested. The separate authority
escalation branch is intentionally unresolved. No paid services, hosted writes
or migrations were used.
