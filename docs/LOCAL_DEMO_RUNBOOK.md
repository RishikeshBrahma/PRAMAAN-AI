# PRAMAAN Local Demo Runbook

## Current operating decision

Use saved synthetic receipts and screenshots while browser verification remains
blocked. The telemetry source is unknown. The commands in this document are
prepared for later approved local use and were not executed in Phase 11.
Do not use them to retry an automatically rejected action.

The React mock preview and in-process API demo have independent state. Starting
both does not connect them. Hosted login, databases and storage are outside this
runbook. No official EY task rules are inferred from the simulated tasks.

## Existing prerequisites

The project root is C:\Users\rishi\Downloads\PRAMAAN AI.
Use its existing .venv-observability Python environment and installed frontend
node_modules. Do not install or upgrade packages during the presentation.
Use separate PowerShell windows for the two servers after approval.

## Backend startup reference

In the first PowerShell window, set only process-local configuration.

```powershell
Set-Location 'C:\Users\rishi\Downloads\PRAMAAN AI'
$env:PYTHONPATH = 'backend;.'
$env:APP_ENV = 'local'
$env:AUTH_MODE = 'mock'
$env:PERSISTENCE_MODE = 'memory'
$env:AI_MODE = 'mock'
$env:ENABLE_LIVE_LLM = 'false'
$env:ENABLE_LIVE_SPEECH = 'false'
$env:ENABLE_LIVE_VISION = 'false'
$env:ENABLE_PAID_LLM = 'false'
$env:ENABLE_FUTURE_AGI = 'false'
$env:ENABLE_FREEMODEL = 'false'
$env:ENABLE_LOCAL_OCR = 'false'
$env:CORS_ALLOWED_ORIGINS = 'http://127.0.0.1:5173'
.\.venv-observability\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Expected startup is a loopback listener on port 8000. The configured memory and
mock modes select the in-memory repository and evidence storage. The existing
.env is still read by Settings, but these process variables override its mode
flags. Never print .env or a complete environment dump. No provider keys are
needed for the presentation.

The API health route is http://127.0.0.1:8000/api/v1/health.
Swagger at /docs may load external documentation assets, so do not use it for
the strict offline demonstration. The plain API server does not inject all
scripted adapters used by the in-process demonstration below.

## Frontend startup reference

In the second PowerShell window, use the installed Vite CLI.

```powershell
Set-Location 'C:\Users\rishi\Downloads\PRAMAAN AI\frontend'
$env:VITE_DATA_MODE = 'mock'
node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort
```

Expected local address is http://127.0.0.1:5173/login. Browser use remains gated
by the unresolved review restriction. The mock preview does not need the API
server. Do not switch VITE_DATA_MODE to live for this presentation.
Stop each server with Ctrl+C and close its dedicated terminal to discard its
process-local environment settings.

## Configuration reference

| Variables | Local presentation setting |
|---|---|
| APP_ENV | local, or test within the existing API runner |
| AUTH_MODE, PERSISTENCE_MODE | mock, memory |
| AI_MODE | mock |
| ENABLE_LIVE_LLM, ENABLE_LIVE_SPEECH, ENABLE_LIVE_VISION | false |
| ENABLE_PAID_LLM, ENABLE_FUTURE_AGI, ENABLE_FREEMODEL, ENABLE_LOCAL_OCR | false |
| CORS_ALLOWED_ORIGINS | Explicit loopback frontend origin |
| PYTHONPATH | backend;. from the project root |
| VITE_DATA_MODE | mock |
| DATABASE_URL and SUPABASE_* | Unused in these memory/mock modes, do not edit or display existing values |
| GROQ_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY, SARVAM_API_KEY, FREEMODEL_API_KEY | Not needed, keep private |
| FI_API_KEY, FI_SECRET_KEY, MOCK_JWT_SECRET | Never display, export into screenshots or copy into frontend configuration |
| VITE_API_BASE_URL, VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY | Not needed by this mock preview |

No secret values are included. Do not add backend credentials to VITE variables,
which can become public bundle content.

## Synthetic scenario and role steps

The UI preview uses its existing rooftop-survey scenario and WO-1042. The API
runner uses the simulated rectangle task. Explain this distinction explicitly.
Use only clearly labelled synthetic files. Never upload the private speech
recordings or real site documents.

1. At /login, enter synthetic preview details and choose Supervisor using
   Preview role. Open Create work order, enter Site D, create it, save its
   assignment and assign an expert. This demonstrates assignment separately.
2. Switch Preview role to Worker. Use the existing WO-1042 Resume task to follow
   the tested seeded journey. Show conflicting width measurements and missing
   document evidence. Push to talk offers Load synthetic transcript in the
   mock preview. Explain that its transcript is scripted.
3. Return to the recommended action, open Review 2.8 m, and Confirm value.
   Choose a synthetic PDF for the document request, check readability, enter
   a synthetic observed value, Save for confirmation and Confirm value.
   Submit for review and accept the confirmation dialog.
4. Switch to Expert, Open dossier, and select rework_requested. Select
   document_reference for recapture, enter a synthetic review remark and
   Save review.
5. Return as Worker, reopen WO-1042, add the revised synthetic document,
   confirm it and submit again. As Expert, inspect Dossier version 2, review
   it and Compare version 1 to demonstrate preserved history.
6. Explain outside-authority escalation and blurred-image handling using the
   API receipt. Do not imply the UI steps above exercise every API branch.

These steps are derived from existing tests. Their complete current browser
execution remains pending. The PDF test fixture establishes a preview link,
not validated PDF rendering. Use an existing valid synthetic document for
eventual manual rendering checks.

## API mock fallback

The existing evaluation.phase97_demo runner creates synthetic evidence,
assigns work, exercises missing fields, conflicts, poor image quality,
confirmation, rework, immutable dossier versions and authority escalation.
It uses FastAPI TestClient, in-memory storage and injected mock adapters.
It does not use the running Uvicorn instance or the preview's state.

After execution is approved, a fresh receipt can be produced with the existing
runner. The network guard restricts Python connections to loopback.

```powershell
Set-Location 'C:\Users\rishi\Downloads\PRAMAAN AI'
$env:PYTHONPATH = 'backend;.'
New-Item -ItemType Directory -Force -Path tmp | Out-Null
.\.venv-observability\Scripts\python.exe -c "import runpy; from evaluation import offline_guard; runpy.run_module('evaluation.phase97_demo', run_name='__main__')" --output tmp/phase11-demo-01.json
```

Choose a new filename on every run. The runner refuses to overwrite a receipt.
The guard does not control host telemetry and does not resolve automatic-review
restrictions. Do not execute this fallback to bypass the unresolved block.

## Saved-artifact fallback available now

Present [phase10-results.json](../evaluation/phase10-results.json) and
[phase97-results.json](../evaluation/phase97-results.json) as recorded results.
The Phase 10 local API run took 1955.24 ms and ended with two dossier versions
and reviewed outcome. This is local mocked processing, not real inference.

Use the saved [worker guidance](phase10_1/screenshots/worker-guidance-390.png),
[speech preview](phase10_1/screenshots/worker-speech-390.png) and
[supervisor assignment](phase10_1/screenshots/16-order-assignment-390.png).
The earlier [expert rework](phase9_7/screenshots/17-expert-rework-390.png) and
[dossier audit](phase9_7/screenshots/18-dossier-audit-390.png) are historical
captures. Label them with their originating phase.

## Backup and recovery

Before an approved rehearsal, make a local, access-controlled copy of only these
three release documents, the named synthetic receipts and named screenshots.
Do not zip the whole repository. Exclude .env files, credentials, recordings,
speech-assets, speech-results, local evidence, browser profiles and session data.
Keep the original files read-only in the presentation workflow. Do not upload
the backup or assume Git ignore rules make a broad archive safe.

- If startup fails, save a sanitized error classification. Do not print settings
  or credentials. Use the saved-artifact presentation without installing fixes.
- If a port is occupied, stop only the known demo process in its own terminal.
  Do not kill unrelated processes or change networking settings.
- If preview state is inconsistent, preserve screenshots first. Reset only the
  isolated synthetic preview storage after approval, or use saved artifacts.
  Do not clear the user's general browser profile or authenticated session data.
- API memory state is lost on restart. Recreate it through a fresh approved
  scenario execution. There is no persistent database to restore or migrate.
- Preserve failed receipts and use a new filename after a corrected rehearsal.
  Never delete exclusive execution markers from historical inference runs.
- If automatic review blocks an action, stop it. Record the rejection and use
  already saved evidence. Do not switch tools to retry it.

## Speech limitations

Historical speech WER is 34/62 (54.84%). Odia and code-mixed examples remain
weak areas. Normalized WER is unavailable because retained receipts lack raw
transcripts. Small synthetic samples do not represent field accuracy.
Require human confirmation of critical numbers and show correction/escalation
as safeguards. The presentation makes no new speech-quality measurement.
