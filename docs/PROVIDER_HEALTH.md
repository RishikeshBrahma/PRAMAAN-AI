# Provider health and routing

Phase 4.1 added deterministic routing and a persistent PostgreSQL health registry. Phase 6.1 adds opt-in HTTP text adapters. The app factory accepts injected registrations for tests and registers configured text adapters only in explicitly enabled live mode. No AI-dependent HTTP routes or background health checker exist. See [Phase 6 review](PHASE6_REVIEW.md).

## Routing

Text and vision use their configured orders. Speech uses the separate voice order. A registration identifies one model per provider and capability, declares structured-output support and declares its billing classification. An adapter must return a validated Pydantic payload and session-authorized source IDs. A later integration must verify per-field provenance and consent before sending data.

Each provider is attempted at most once per request. The router enforces a total deadline, a per-attempt deadline and a maximum call count. It skips missing capabilities, unavailable health scopes, unconsented requests and billing restrictions. Invalid input and safety refusal stop fallback. Invalid output may fall back without changing provider health. A missing or inaccessible registry fails closed for AI requests. Existing deterministic endpoints continue to work.

## Health and recovery

Health is keyed by provider, model and capability. A reserved provider-wide scope records authentication failures and quota exhaustion across all models and capabilities. This conservative policy can block an otherwise usable model until the operator resets the scope. Rate limits and transient failures ordinarily affect only the model and capability scope.

- AVAILABLE permits requests.
- RATE_LIMITED and DEGRADED permit one recovery probe after their cooldown.
- QUOTA_EXHAUSTED permits one probe only after an explicit known quota reset. Retry-After alone does not establish a quota reset.
- AUTH_FAILED and DISABLED require an operator reset.

PostgreSQL row locks serialize probe acquisition. A generation and probe token fence stale results. A crashed probe expires after its lease and grace period. Normal successful calls update the last-success timestamp. Transition events are append-only. Logs record scope fingerprints, decisions, attempt counts and latency without payloads, keys or raw provider errors.

FreeModel rate limits also apply to the provider-wide scope because its limits
are shared across models. See [FreeModel integration](FREEMODEL_INTEGRATION.md)
for its separate allowance events and configuration.

The router accepts structured error metadata from adapters. Provider adapters must map actual SDK errors to AdapterFailure and supply a quota reset only when its meaning is known. HTTP 429 and generic RESOURCE_EXHAUSTED are treated as temporary rate limits unless an explicit quota code identifies exhaustion. Provider-specific codes are conservative and require verification when live adapters are added.

## Configuration

- LLM_TEXT_ORDER and LLM_VISION_ORDER retain the existing priority order defaults.
- VOICE_PROVIDER_ORDER defaults to sarvam.
- LLM_MAX_CALLS limits calls per request. LLM_TEXT_DEADLINE_SECONDS, LLM_VISION_DEADLINE_SECONDS and VOICE_DEADLINE_SECONDS bound total time.
- PROVIDER_ATTEMPT_TIMEOUT_SECONDS defaults to 8.
- PROVIDER_RATE_COOLDOWN_SECONDS and PROVIDER_DEGRADED_COOLDOWN_SECONDS default to 60 when Retry-After is absent.
- PROVIDER_PROBE_GRACE_SECONDS defaults to 5.
- PROVIDER_FREE_TIER_ALLOWLIST is empty by default. A real adapter would also need explicit free billing classification and allowlisting. Mock mode still blocks every real adapter.
- AI_MODE defaults to mock. Live mode also requires ENABLE_LIVE_LLM=true. Paid registrations additionally require ENABLE_PAID_LLM=true and explicit paid billing classification. Unknown billing is blocked. Keep paid access disabled until separately approved.

An operator must verify provider billing and quota settings before any future live integration. An allowlist cannot guarantee that a provider account will never incur charges.

## Operations

Apply the reviewed additive migration with python -m alembic upgrade head from the repository root. The registry uses the existing database connection and schema. No background polling or paid health checks occur.

A database-authorized operator can inspect or change a scope from the backend directory. The example model is synthetic.

```powershell
python -m app.ai.providers.health_admin status --provider groq --model synthetic-model --capability text
python -m app.ai.providers.health_admin disable --provider groq --model synthetic-model --capability text
python -m app.ai.providers.health_admin reset --provider groq --model all-models --capability all
```

Reset only after verifying credentials or quota recovery. The status command lazily creates an AVAILABLE entry for an unseen scope. Restrict database access to authorized operators. There is no public administration endpoint.

## Current limitations

- The persistent registry depends on PostgreSQL. AI routing fails closed when registry access fails. Deterministic endpoints remain usable when their own repository is available.
- Provider-wide scopes assume one credential and billing account per provider per deployment. Multiple accounts would require a non-secret account identifier.
- Error classification has been tested with synthetic metadata, including Google ErrorInfo and unsupported model responses. Live provider error codes, headers, quota reset semantics and billing behavior remain unverified.
- The offline console report uses a memory registry and fake adapters. It cannot establish current provider availability or quota.

The administrator-only `GET /api/v1/provider-diagnostics` endpoint reads health without probing providers. Recent request reports are bounded to the current process. Model identifiers are fingerprints. Unknown costs remain null. A disabled model scope requires an operator reset after configuration is corrected.

## Reference material

The classification policy uses structured metadata and conservative defaults. Relevant provider references include [OpenAI errors](https://developers.openai.com/api/docs/guides/error-codes), [Groq rate limits](https://console.groq.com/docs/rate-limits), [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) and [Sarvam API reference](https://docs.sarvam.ai/api-reference/introduction).
