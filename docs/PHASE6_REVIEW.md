# Phase 6 review

## Phase 6.1 outcome

Implemented structured text adapters for Groq, Gemini and OpenAI in `backend/app/ai/providers/text.py`. The existing router owns selection, deadlines, health, consent and billing policy. The app factory registers configured adapters only when live mode is explicitly enabled. No AI HTTP endpoint or automatic extraction workflow was added.

The adapters accept bounded text sources and requested field keys. They validate output with Pydantic, reject unknown fields and source IDs, and accept only supplied locators. Results are unconfirmed candidates. A valid schema and source reference cannot establish factual accuracy. Empty results remain empty. The future deterministic service integration must authorize sources and revalidate candidates before persistence.

Each attempt makes one HTTP request without redirects or automatic retries. The router handles existing failure classification and fallback. Successful results include provider/model scope, latency, attempt count and token usage when supplied. Logs contain a scope fingerprint, outcome and numeric usage. Cost is explicitly unknown until a verified pricing source is integrated. OpenAI requests set `store=false`. Provider retention policies still require separate review.

## Configuration and controls

- Defaults remain `AI_MODE=mock`, `ENABLE_LIVE_LLM=false` and `ENABLE_PAID_LLM=false`.
- Configure `GROQ_TEXT_MODEL`, `GEMINI_TEXT_MODEL` or `OPENAI_TEXT_MODEL` and the corresponding API key. No model is selected by default.
- Set the matching `*_TEXT_BILLING` to `free`, `paid` or `unknown`. Unknown is blocked. Free billing also requires the provider in `PROVIDER_FREE_TIER_ALLOWLIST`. Paid billing requires the separate paid flag.
- Live mode requires both `AI_MODE=live` and `ENABLE_LIVE_LLM=true`. Requests must also carry consent. These settings do not authorize a live test. Obtain explicit approval for the provider, model, data and request budget first.
- `GEMINI_API_KEY` takes precedence when nonempty. `GOOGLE_API_KEY` is the fallback. No existing secret files were changed.

An operator’s billing classification cannot guarantee zero charges. Do not enable a provider without verifying its account terms and limits.

## Provider references

The REST implementation uses the already locked HTTPX dependency. No provider SDKs or additional runtime packages were installed.

- [Groq structured outputs](https://console.groq.com/docs/structured-outputs) documents strict JSON schema on selected models, including `openai/gpt-oss-20b`. [API reference](https://console.groq.com/docs/api-reference) documents chat completions.
- [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output) and [generateContent](https://ai.google.dev/api/generate-content) document JSON schema generation. The [Gemini 3.5 Flash-Lite model page](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) lists structured output support.
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat) documents chat-completion JSON schema and refusals. The [GPT-5.4 mini model page](https://developers.openai.com/api/docs/models/gpt-5.4-mini) lists structured outputs and chat completions.

These are documentation checks as of 2026-12-19. Model availability and schema acceptance for the configured account remain unverified. No model ID is pinned in application defaults.

## Verification

- PostgreSQL-enabled backend regression passed 79 tests and skipped 1 in 129.66 seconds. The private Supabase Storage test requires separate opt-in.
- After the final OpenAI request privacy setting, the local backend suite passed 76 tests and skipped 4. PostgreSQL and storage tests require opt-in.
- The text-adapter tests use HTTPX mock transports for all three request and response shapes, usage, source and locator checks, malformed output, refusals, errors, fallback, billing and opt-in gates.
- Five Streamlit tests passed. The corrected reference OpenAPI document passed the OpenAPI spec validator. Python type checks and dependency compatibility checks passed.
- No live AI provider calls were made.

## Remaining work

Phase 6.2 will verify and expand provider-specific error handling using sanitized fixtures. Speech, vision, document extraction, durable usage and cost accounting, and end-to-end persistence remain pending. The adapters have no live account verification. The app does not yet expose an extraction endpoint or connect candidates to task sessions.
