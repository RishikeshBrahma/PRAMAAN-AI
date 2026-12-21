# FreeModel integration

Phase 6.7 adds an optional, synthetic-only structured text adapter. The default remains
`ENABLE_FREEMODEL=false`, `AI_MODE=mock` and `ENABLE_PAID_LLM=false`. Existing provider
orders, workflows, schemas and frontend behavior remain unchanged. Vision and speech
are not registered for FreeModel.

## Provider documentation

Reviewed on 21 December 2026:

- [Free plan](https://freemodel.in/docs/free-plan) and [quickstart](https://freemodel.in/docs/getting-started)
  document the OpenAI-compatible endpoint, 1,000,000 free allowance tokens per 30-day
  cycle, 30 requests/minute and three parallel requests across the account.
- [Token accounting](https://freemodel.in/docs/pricing-and-tokens) documents model
  multipliers and reasoning/output weights. Free tokens are consumed first and paid
  plan tokens can be used afterward on a paid account.
- [JSON mode](https://freemodel.in/docs/json-mode) documents JSON schema requests
  and warns that the gateway may retry without the schema if an upstream rejects it.
  The application validates every response and its source references.
- The [DeepSeek model page](https://freemodel.in/models/deepseek-v4-1-flash-1017)
  and [GLM model page](https://freemodel.in/models/glm-5-3-flash) list free-plan
  and JSON capabilities. Both allowlisted IDs have a 1× multiplier and output
  weight 1. DeepSeek also advertises vision, but no vision adapter is enabled.
  Its model page reported maintenance during review. Account access, schema
  enforcement and actual availability have not been verified live.
- [Error codes](https://freemodel.in/docs/errors) and [rate limits](https://freemodel.in/docs/rate-limits)
  inform classification. Live gateway behavior and upstream safety handling remain
  unverified.

## Configuration

Use the root environment file or deployment secret manager. Never commit a key.

| Variable | Default / purpose |
| --- | --- |
| `ENABLE_FREEMODEL` | `false`, explicit provider opt-in |
| `FREEMODEL_API_KEY` | Empty, SecretStr |
| `FREEMODEL_BASE_URL` | `https://freemodel.in/v1`, official HTTPS endpoint only |
| `FREEMODEL_MODEL` | `deepseek-v4.1-flash-1017`; alternatively `glm-5.3-flash` |
| `FREEMODEL_ACCOUNT_CONFIRMED_FREE` | `false`; operator attests a dedicated free account with no paid plan |
| `FREEMODEL_CYCLE_ANCHOR` | Empty; verified account cycle start, ISO 8601 with timezone |
| `FREEMODEL_INITIAL_USED_TOKENS` | Empty; observed usage at initial setup for that cycle |
| `PROVIDER_FREE_TIER_ALLOWLIST` | Existing list, must explicitly include `freemodel` |
| `LLM_TEXT_ORDER` | Existing order; explicitly include `freemodel` at the desired position |

Registration also requires live LLM enablement, paid execution disabled, PostgreSQL
persistence, and the configured account fields. Confirm the free plan and absence of
paid tokens in the dashboard before attesting. Keep the account dedicated to this
deployment, use the same configuration across replicas, and preserve the anchor and
initial usage across restarts. If the provider's cycle or account changes, stop
routing and reconcile the ledger with the dashboard before reconfiguration. Do not
set usage to zero without verifying it.

## Accounting and recovery

The PostgreSQL implementation serializes account reservations with a transaction
advisory lock. It appends reservation and settlement events to the existing immutable
provider health event table. The event key contains the allowlisted model ID and a
random lease ID. No evidence or credentials are stored. No schema migration is
required. Health transitions remain separate from the `fm_budget_*` event types.

The ledger shares the allowance across both models and all application replicas.
It reserves a conservative 134,144 tokens before each request, then settles using
reported prompt tokens plus 1.5 times completion tokens, multiplied by the model's
configured multiplier. Completion tokens include thinking according to the provider
documentation. Unknown or failed outcomes retain the reservation. Oversized
reported usage is charged in full. Requests are limited to 64,000 serialized bytes
and 2,048 output tokens. This deliberately conservative reservation can reject
requests while some allowance remains. A crash leaves the reservation charged and
the concurrency lease expires after 180 seconds.

The rolling 60-second window allows 30 reservations and at most three active leases.
A 429 honors Retry-After through the health registry, with the configured cooldown
when absent. A delay longer than one day disables the scope until an operator reset
to avoid retrying early. A 402 blocks the whole provider, including other models.
Only `tokens_exhausted` with a configured cycle establishes an automatic reset;
key limits and other 402 responses require operator intervention. Authentication
failures block the provider, while unsupported models and paid-plan restrictions
disable the model scope. Invalid input does not affect health. Safety refusals stop
fallback. Malformed FreeModel output also stops fallback because it may contain an
unstructured refusal. Existing router deadlines, consent, source validation and billing gates
still apply.

Provider health can be reset with the existing database-authorized health CLI.
A health reset does not erase allowance accounting. The local budget cannot see
usage from other clients or independently verify the provider's billing state.
Provider-side limits and dashboard monitoring remain necessary. PostgreSQL failure
blocks FreeModel requests. The ledger grows append-only and needs operational
capacity monitoring.

## Synthetic data and verification

Only internal requests explicitly marked synthetic may select FreeModel. The
existing application evidence endpoints do not set this flag, so uploaded evidence
cannot be sent to FreeModel. The existing offline verification utility supports the
provider, and its live mode requires explicit approval, a single synthetic request,
the configured model and the existing billing controls. No live request was made
during Phase 6.7.

Privacy, retention, upstream processing and provider terms require review before
any real evidence is considered. The synthetic flag is a trusted internal assertion,
not a classifier of user content. Do not set it for arbitrary uploads. Live model
capabilities, account limits, billing and provider error behavior remain unverified.

## Verification results

Mocked tests cover extraction, malformed output, source attribution, refusals,
authentication, quota, rate limits, shared concurrency, recovery and billing gates.
An isolated PostgreSQL 17 cluster verified atomic reservations, settlement
idempotency and persistence across new connections. The focused suite passed
25 tests, including the isolated accounting test. The full regression against
an isolated PostgreSQL 17 cluster passed 183 tests with 8 skipped and one
LangChain deprecation warning. Live AI and hosted tracing were disabled.

The skips covered local OCR, private Supabase Storage, the optional Future AGI
dependency and tests requiring a separately selected PostgreSQL binary directory.
The FreeModel isolated test was run separately as described above. No live
provider access, billing, privacy or upstream safety verification was performed.
