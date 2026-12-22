# Five-Minute PRAMAAN Demonstration

Use saved artifacts while interactive verification is blocked. The optional
interactive actions below are for a later approved rehearsal. Keep recordings,
credentials, private browser tabs and environment files off screen.

| Time | Show | Suggested narration |
|---|---|---|
| 0:00–0:30 | Worker guidance screenshot | “PRAMAAN helps a worker collect evidence, confirm observations and prepare a dossier for expert review. This is synthetic demonstration data. The organizer's task rules are not assumed.” |
| 0:30–1:05 | Supervisor assignment screenshot | “The supervisor assigns work and a reviewer. The application separates worker, supervisor and expert responsibilities. Recorded local API tests check authorization.” |
| 1:05–1:50 | Worker conflict guidance and scripted speech screenshot | “Here the width measurements conflict and evidence is missing. The next action asks for resolution. This speech preview is scripted. Critical values require worker confirmation.” |
| 1:50–2:30 | Phase 10 receipt, local_api_demo and historical expert rework capture | “Local mocked API processing tested blurred evidence, corrections and confirmation. Expert rework produces another dossier version while preserving the earlier review.” |
| 2:30–3:15 | Historical dossier audit capture and two-version receipt | “The expert reviews the revised dossier. Source references and revision history remain available. A separate synthetic branch tests escalation when a request is outside worker authority.” |
| 3:15–4:05 | Phase 10 comparison table | “Across eleven numeric variants, adaptive guidance selected the expected next action eleven times. The static checklist did so five times. These are deterministic variants within our simulated task, not a field accuracy claim.” |
| 4:05–4:40 | Release checklist and speech limitations | “Backend regression recorded 258 passes, with 14 opt-in checks skipped. Frontend unit tests recorded 40 passes. Historical speech WER was 54.84%, so human confirmation and correction remain essential.” |
| 4:40–5:00 | Pending readiness items | “Browser verification remains pending because automatic review reported unexplained telemetry. No new inference or hosted operation is used for this presentation. The next release gate is approved browser verification.” |

## Optional interactive sequence after approval

Follow the [runbook](LOCAL_DEMO_RUNBOOK.md) using the seeded WO-1042 journey.
Show Supervisor assignment, Worker conflict resolution and confirmation, Expert
rework, then Worker resubmission and Expert version comparison. Rehearse the
full sequence before attempting it within five minutes. Use the saved captures
if timing or state prevents completing the sequence.

The UI preview and API runner are separate demonstrations. Say this when moving
between them. Do not claim that a screenshot proves current browser success or
that a generated WAV paired with scripted text measures speech recognition.

## Presenter recovery cues

If a screen or process fails, say “I will show the saved synthetic result from
the recorded local test.” State its originating phase. Do not improvise hosted
login, live speech, provider requests or billing changes.

If asked about production readiness, explain that browser completion,
physical-device checks, hosted deployment behavior and real field accuracy
remain unverified. The scope presented here is local workflow reliability with
synthetic data and mocked providers.
