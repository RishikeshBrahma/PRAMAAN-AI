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

## Phase 6.2 outcome

Added offline configuration inspection and an explicitly gated single-request verification utility in `backend/app/devtools/verify_providers.py`. It checks model syntax and documented examples, and can check a synthetic length candidate after separate approval. A billing label and allowlist are operator attestations. Neither establishes account eligibility or guarantees zero charges.

The current offline inspection found no configured keys or text model IDs for Groq, Gemini or OpenAI. Billing eligibility is unknown. No live request was made. Official documentation describes supported model families and structured outputs, but account access, schema acceptance and actual error behavior remain unverified. Live verification requires explicit approval of provider, model, request count and data, plus an authorized configuration.

Extended sanitized error handling and existing deterministic fallback, including unsupported model scopes and Google structured error reasons. Recovery leases, deadline limits and billing gates remain in place. Simulated errors cover rate limits, quota, credentials, timeouts, server failures, refusals and invalid output. No provider was deliberately exhausted.

Added optional manual Future AGI tracing, disabled by default, and administrator-only sanitized diagnostics. The Streamlit console reads the existing backend diagnostics endpoint. Traces use an allowlist of metadata. See [Future AGI setup and privacy](FUTURE_AGI_INTEGRATION.md).

## Phase 6.2 verification

- PostgreSQL-enabled backend regression passed 97 tests and skipped 2 in 115.56 seconds. The private storage probe requires separate opt-in. The optional Future AGI SDK test is skipped in the core environment.
- The optional SDK was tested with an in-memory exporter. No hosted traces were sent. A separate optional-environment backend run passed 94 tests and skipped 4 without PostgreSQL or storage opt-in.
- Six Streamlit tests passed using mocked API responses.
- Reference and generated OpenAPI specifications passed validation. Contract response tests and type checks passed.
- No live AI calls were made. Defaults remain `AI_MODE=mock`, `ENABLE_PAID_LLM=false` and `ENABLE_FUTURE_AGI=false`.

## Remaining work

Live provider compatibility, account billing eligibility, provider error metadata and hosted trace delivery remain unverified. Speech, vision, document extraction, durable usage and cost accounting, and end-to-end candidate persistence remain pending. The app does not expose an extraction endpoint or connect AI candidates to task sessions.

## Controlled live verification — 2026-12-19

The operator approved up to one request each for Groq `openai/gpt-oss-20b` and Gemini `gemini-3.5-flash-lite`, using the synthetic length sentence and a generated source ID. One metadata-only Future AGI trace was also conditionally approved. All approvals require verified free-tier eligibility. OpenAI was excluded. No retries were authorized.

| Service | Local configuration | Result |
| --- | --- | --- |
| Groq | Key and model ID absent, billing unknown | Skipped |
| Gemini | Key and model ID absent, billing unknown | Skipped |
| OpenAI | Key and model ID absent, billing unknown | Excluded |
| Future AGI | Both tracing credentials absent | Skipped |

The free-tier allowlist was empty. Account eligibility and the Future AGI project could not be confirmed. No external requests or hosted traces were sent. No live values, units, source references, latency, token usage, cost or unsupported-model responses were observed. The proposed budget was two extraction requests and one trace, and actual usage was zero for each. Cost per live request remains unknown.

The [Groq structured output guide](https://console.groq.com/docs/structured-outputs) lists GPT-OSS 20B for strict mode. [Google's structured output guide](https://ai.google.dev/gemini-api/docs/structured-output) describes JSON schema support. [Groq pricing](https://console.groq.com/docs/models) and [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) show paid usage options. Public documentation cannot establish this account's free-tier eligibility. [OpenAI structured output documentation](https://developers.openai.com/api/docs/guides/structured-outputs) was reviewed without calling the API.

Injected provider health, router, text adapter and Phase 6.2 tests passed 64 with 1 optional SDK test skipped in the core environment. Safe defaults remained `AI_MODE=mock`, `ENABLE_LIVE_LLM=false`, `ENABLE_PAID_LLM=false` and `ENABLE_FUTURE_AGI=false`. Phase 6.3 has not started.
