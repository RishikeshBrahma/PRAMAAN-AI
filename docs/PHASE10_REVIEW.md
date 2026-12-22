# Phase 10 Local Reliability and Evaluation

Completed local evaluation on 22 December 2026. The saved receipt is
[phase10-results.json](../evaluation/phase10-results.json). Historical datasets,
expectations and Phase 9.7 receipts remain preserved.

## Results

| Check | Result |
|---|---|
| Backend regression with external Python connections blocked | 258 passed, 14 skipped, 2 warnings |
| TypeScript | Passed |
| ESLint | Passed |
| Production Vite build | Passed |
| Vitest | 40 passed in 11 files |
| Versioned synthetic evaluation | 36 passed, 14 real-inference cases skipped |
| Additional numeric variants | Adaptive matched all expected fields in 11/11 cases |
| Playwright Chrome | Interrupted before final result collection, completion unverified |

The backend skips comprise two optional Tesseract checks, eleven PostgreSQL
checks and one hosted private-storage check. No migrations or hosted checks
were performed. Warnings concern LangGraph serialization defaults and ignored
batch settings in an in-memory telemetry test. The build reported harmless
third-party pure-annotation warnings.

The existing API demonstration was rerun with actual FastAPI handlers,
in-memory repositories and mock providers. It exercises assignment, missing
fields, contradictory observations, numeric confirmation, worker correction,
poor-quality images, dossier submission, expert rework, version history,
idempotency and outside-authority escalation. Authorization and privacy
regressions passed against synthetic data.

Provider tests simulate authentication errors, rate limits, quota exhaustion,
timeouts, service unavailability, recovery and refusal. They verify bounded
fallback, quota blocking and refusal without inappropriate fallback.
No new production defect was confirmed in this evaluation.

## Adaptive comparison

Both policies received identical fixtures. Eleven numeric variants multiply
existing snapshot values by seven while preserving their reference labels.
These measure deterministic invariance within the simulated rectangle task.
They do not establish performance on independently authored task domains.

| Measure | Adaptive | Static checklist |
|---|---|---|
| Missing-field exact match | 11/11 | 11/11 |
| Missing required image/source detection | 1/1 | 0/1 |
| Positive contradiction detection | 2/2 | 0/2 |
| Correct next action | 11/11 | 5/11 |
| Completion-state agreement | 11/11 | 6/11 |
| Source-reference integrity agreement | 11/11 | 11/11 |
| False-ready decisions among incomplete cases | 0/8 | 5/8 |
| Unnecessary requests among requests issued | 0/5 | 1/3 |

The receipt contains per-case outputs, failures and latency. Timing uses
15 measured repetitions per policy per case after a warm-up. API demonstration
latency is separately recorded. These measurements include local test overhead.
They do not estimate deployed network or real inference latency.

The saved run measured median policy latency of 0.4024 ms for adaptive planning
and 0.0235 ms for the checklist. The local API demonstration completed in
1955.24 ms with two dossier versions and final reviewed outcome.

## Reproduction

From the project root in PowerShell, use the existing environment.
Choose a fresh receipt filename because existing files are never overwritten.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.phase10_readiness --output evaluation/phase10-repeat.json
.\.venv-observability\Scripts\python.exe -m pytest -p evaluation.offline_guard backend/tests -q
```

The runner selects test authentication, in-memory persistence and mock AI,
disables live providers, paid execution and Future AGI, and installs a
Python loopback-only network guard before importing application code.
The pytest plugin blocks external Python DNS and connections. It is a test
guard, not an operating-system firewall or subprocess security boundary.

Frontend verification used the installed TypeScript, ESLint, Vite and Vitest
CLIs directly. No dependency installation was required.

## Limitations and remaining risks

- Fourteen live-inference fixtures were skipped in this run. Historical live
  receipts remain separate from fresh local results.
- Historical speech analysis reports 34 errors over 62 reference words,
  WER 54.84%. Per-language measurements are included in the receipt.
  Raw transcripts are unavailable for normalized WER. Odia and code-mixed
  accuracy remain material demo risks.
- No new live AI requests, hosted evaluations, database access, storage access,
  billing changes or deployment were part of this evaluation. External service
  cost for the intended local workflow is zero. Production cost is unmeasured.
- Initial backend and frontend command result collection was rejected by
  automatic review after it reported attempted telemetry to
  dc.services.visualstudio.com. Its origin and delivery were not established.
  Backend verification subsequently passed with the Python network guard.
  Installed frontend CLIs subsequently completed local checks successfully.
- Browser completion remains unverified following interruption. Firefox,
  WebKit and physical-device microphone/camera checks are not covered here.
- Hosted persistence, concurrency across deployed workers, production latency
  and current provider quotas remain outside this local evaluation.

Test tooling now permits competition screenshots in a separate Phase 10
directory to preserve historical captures. No product architecture or
authorization policy changes were required. Phase 10 stops at local verification.
