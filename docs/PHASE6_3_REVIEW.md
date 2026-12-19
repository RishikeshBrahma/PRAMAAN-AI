# Phase 6.3 — Sarvam speech

## Implementation

Added bounded REST adapters for Saaras v4 transcription and Bulbul v3 synthesis. Speech uses the existing provider health registry, deadlines, billing policy and optional metadata-only tracing. Future AGI remains disabled by default and requires no account for this phase.

The transcription endpoint reads authorized private audio evidence, validates mono 16-bit PCM WAV up to 30 seconds, and measures basic signal level and clipping. Other uploaded formats remain evidence but require conversion to WAV before this transcription path. These checks cannot establish intelligibility or transcription accuracy.

Transcripts are stored as private text evidence with the original audio ID in evidence metadata. The existing idempotency lock serializes a transcription request and records an audit event. The bounded provider call occurs while that lock and its transaction are held. This limits duplicate calls at the cost of holding a database connection during inference.

Extraction sends the authorized transcript through the existing text router after separate consent. Typed text evidence uses the same extraction path through a separate endpoint. It validates source references and normalizes against the session template. Speech suggestions link both the transcript and original audio. Numerical suggestions and uncertain text receive targeted confirmation prompts. Suggestions are never automatically saved or confirmed. Workers can record them through the existing observation API and confirm or correct them through the existing deterministic workflow.

The temporary Streamlit console provides start/stop microphone recording, explicit submission, transcript review, extraction suggestions and optional spoken responses. Manual text evidence and text responses remain available when speech is unavailable. Browser microphone access requires a secure context or localhost.

## Configuration and safeguards

- Defaults remain `AI_MODE=mock`, `ENABLE_LIVE_SPEECH=false`, `ENABLE_LIVE_LLM=false`, `ENABLE_PAID_LLM=false` and `ENABLE_FUTURE_AGI=false`.
- Live speech registration requires a server-side `SARVAM_API_KEY`, explicit live mode and `ENABLE_LIVE_SPEECH=true`. Set `SARVAM_SPEECH_BILLING=free` and allowlist `sarvam` only after independently verifying the account's eligibility. Unknown and paid billing are blocked with paid execution disabled.
- Each speech request requires explicit consent. Obtain approval for the provider, model, data and request budget before enabling live calls. An allowlist cannot guarantee zero charges. Never put keys in the console or source control.
- LLM extraction has its own live enablement, billing and consent gates. Text and audio are excluded from telemetry attributes. No live provider or hosted tracing requests were made in this phase.
- No database migration was needed. Transcript provenance uses the existing evidence metadata and private storage.

## Documentation and pending live verification

The [Sarvam STT REST guide](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api) documents the 30-second limit and Saaras v4. The [language guide](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/how-to/specify-language-codes) lists Hindi, English and Odia. The [REST reference](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) documents code-mix mode. The [TTS reference](https://docs.sarvam.ai/api-reference/text-to-speech/convert) documents Bulbul v3, language codes and base64 WAV responses. These are documentation checks.

Live recognition and synthesis quality, code-mixed accuracy, account access, pricing and latency remain unverified. A future approved test should use short synthetic clips in each language, including code-mixed and noisy examples, and compare numbers and units with a human reference. Verify billing before any request. No speech quality benchmark or professional decision is claimed.

## Verification results

- PostgreSQL-enabled backend regression passed 108 tests and skipped 2 in 198 seconds. Private Supabase Storage requires separate opt-in. The optional Future AGI SDK test is skipped in the core environment.
- The optional SDK environment passed 28 focused Phase 6.2 and speech tests using an in-memory exporter.
- Eight Streamlit tests passed, including typed fallback and targeted confirmation. Microphone capture was not tested in a real browser.
- Both OpenAPI specifications passed validation. Type checks passed for the changed backend modules.
- Sarvam request shapes, rate-limit handling, billing gates, authorization, idempotency and source linkage were tested with synthetic data and injected adapters. No live speech or LLM requests were made.
