# PRAMAAN AI local competition demonstration

This is a synthetic rectangle task using the simulated task pack. It does not
represent official EY task rules.

## Repeat the API demonstration

From the repository root, using the existing observability environment

~~~powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.phase97_demo
~~~

The runner uses an in-process FastAPI client, memory storage, mock identity
tokens and scripted adapters. It creates and assigns a work order, captures
synthetic evidence, checks missing fields and contradictions, uploads a blurred
image, confirms the latest revision, submits a dossier, requests expert rework,
records a correction and reviews version 2. A separate unresolved assignment
exercises outside-authority escalation. No hosted service is contacted.

The speech fixture is a generated WAV signal paired with a scripted Hindi-English
transcript from the existing mock adapter. It demonstrates the workflow only.
It does not measure speech recognition accuracy.

For a new machine-readable receipt, choose a new output filename

~~~powershell
.\.venv-observability\Scripts\python.exe -m evaluation.phase97_demo --output tmp/competition-run-2.json
~~~

The output file is exclusive and existing receipts are preserved. Latency is
local elapsed time and includes test client overhead.

## Explore the synthetic UI

~~~powershell
Set-Location frontend
$env:VITE_DATA_MODE = 'mock'
npm run dev
~~~

Open the local URL printed by Vite. Use /login and the explicit development
preview role selector. The UI preview has its own local synthetic state.
It does not share the in-process API runner's state. Follow the worker's
recommended actions, then switch to the expert preview for review and rework.
Use the supervisor preview for assignment. Never enter real evidence in this
preview. Stop the server with Ctrl+C.

## Verify the preview

From the root

~~~powershell
.\frontend\run-competition-qa.ps1
~~~

This runs the existing management preview tests using installed Chrome and
saves synthetic mobile screenshots under docs/phase9_7/screenshots. The wrapper
starts and stops its own local Vite process.
