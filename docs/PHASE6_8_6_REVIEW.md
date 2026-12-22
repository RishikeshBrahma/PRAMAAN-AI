
# Phase 6.8.6 Speech Evaluation

## Groq reconciliation

User-executed extraction cases 02–04 passed with one attempt each.
Latencies were 1234.0, 1672.0 and 906.0 ms respectively.
Their receipts and historical failures remain unchanged. Receipt hashes and
reported results are recorded in results/phase686-groq-reconciliation.json
under evaluation/future_agi. Raw outputs were not retained for independent
semantic verification.

## Speech fixtures

The ten original version 1.0.0 scripts and expectations remain unchanged.
speech-recording-guide-v1.json contains the local recording guide.
The existing Windows voice check found no installed accessible voices.
No spoken recordings were fabricated. Supply locally synthesized or explicitly
consented recordings without personal information, named according to the guide.
Use mono 16-bit PCM WAV, 8–48 kHz, up to 30 seconds. Cases 09 and 10 need
reviewed ambiguous or inaudible audio. Review pronunciation and code mixing.

Prepare assets locally from the project root with the existing environment.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase686_speech prepare recordings speech-assets
```

Preparation adds reproducible noise to cases 04 and 08 and records hashes.
Review every resulting WAV and its reference script before setting its
manifest reviewed field to true. Keep consent records and audio in approved
private storage. The asset directories should remain outside version control.

## Evaluation

The runner reuses the Sarvam saaras:v4 STT adapter and router. It reports
word edit distance and WER, conservative critical-number matching, local source
association, confirmation recommendations, latency and sanitized failures.
Word segmentation preserves Indic combining marks. Number matching is lexical
and incomplete. Source association is assigned locally and does not establish
provider attribution. Confirmation recommendations require human review.
No extraction model or interactive confirmation workflow is evaluated here.

Live execution requires configured Sarvam credentials, free billing classification,
allowlist membership, explicit flags and independently confirmed current free
allowance and hard-stop behavior. No paid use or hosted telemetry is enabled.
After those checks and audio review, authorize at most ten single-attempt calls.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase686_speech live speech-assets speech-results --execute --confirm-current-free-tier
```

Independent started markers prevent retries after interruption. Review usage
before any separately authorized recovery. Results omit raw audio and transcripts.

## Verification and limitations

18 focused offline tests passed with one dependency warning. Mocked HTTP tests
verify scoring and failure handling. No live speech accuracy has been measured.
Real audio preparation and review remain pending. No live requests, hosted writes
or migrations were performed. Phase 9.6 remains unstarted.
