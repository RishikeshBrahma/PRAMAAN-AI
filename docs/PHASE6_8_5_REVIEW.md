# Phase 6.8.5 — Real inference diagnostics

The historical 234.02 ms attempt recorded only a degraded outcome. Its exact
cause cannot be recovered from that receipt. No live request was made during
this phase.

## Contract and diagnostics

The configured endpoint is `https://freemodel.in/v1/chat/completions`, with
Bearer authentication and model `deepseek-v4.1-flash-1017`. The
[chat contract](https://freemodel.in/docs/chat-completions) documents messages,
max_tokens and the choices/message response. The
[structured output guide](https://freemodel.in/docs/json-mode) documents
json_schema and warns that the gateway may drop unsupported formatting.
The adapter validates JSON and source attribution locally. The configured
attempt timeout is 8 seconds, bounded by the router deadline.

Sanitized attempt reports now include HTTP status and a fixed failure
classification where available. DNS, connection, timeout, authentication,
model, rate, quota, request and output failures are distinguished. No raw
provider messages, credentials or prompts are retained. DNS classification
requires a resolver exception in the transport's exception chain.

The four real extraction cases retain their original input and expectations.
The remaining four extraction fixtures are offline adapter cases. Hosted
Future AGI data and traces remain unchanged. The existing hosted verification
and pending billing evidence are documented in the Phase 6.8.4 review.

## Manual smoke

From the project root in Windows PowerShell, after independently verifying
the current free key, model, remaining allowance and hard stop in the
[FreeModel dashboard](https://freemodel.in/docs/free-plan), explicitly authorize
one synthetic request with the following command.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase685_smoke --execute --confirm-current-free-tier
```

The command uses process-local live settings, paid disabled, one provider,
one attempt and no hosted telemetry. It prints case status and sanitized
attempt details. A pass requires matching the reference field, value, unit and
source. A blocked or failed result is not a model accuracy measurement.
The exclusive `tmp/phase685-smoke.json` marker prevents repeat execution.
Check provider usage and the marker after interruption. Review the failure
classification and current free allowance before authorizing any future
attempt. Do not delete the marker to retry an ambiguous request.

## Offline verification

Focused tests cover mocked HTTP failures, DNS and connection errors,
timeouts, parsing and structured validation. Existing router, FreeModel and
evaluation regression tests were run locally. No live inference, billing
changes or migrations occurred. Phase 9.6 remains unstarted.

## Service unavailability and alternative-provider preparation

The user reported a manual FreeModel attempt for `observation_extraction-01`
with HTTP 503, degraded outcome, 1656.0 ms latency and null failure detail.
This establishes observed service unavailability. The upstream cause is unknown.
The original `tmp/phase685-smoke.json` receipt and exclusive marker were
preserved. Its local SHA-256 was
`51C511748D5F056A85A4DF8E80CC9601D0722D45CD67D328DE9A01E51132B1CA`.

The HTTP adapter previously assigned details for selected statuses only.
HTTP 503 now receives the fixed `service_unavailable` detail through the
shared HTTP failure constructor. The router still classifies it as degraded.
The health registry applies its configured degraded cooldown, then permits
one demand-driven recovery probe. Success restores availability. This does
not schedule a FreeModel retry.

Groq and Gemini use the existing structured text adapter and router. The
alternative smoke command selects only the named provider, allows one attempt,
uses the original synthetic case and disables hosted telemetry and paid use.
It requires an existing free billing classification, allowlist entry, model
and credential, plus an explicit current free-tier confirmation. These local
settings do not independently establish provider billing eligibility.

The local environment had neither Groq nor Gemini credentials or text models
configured; both billing classifications were unknown and neither provider
was allowlisted. No alternative is currently ready to execute here.
Independently verify the selected account, exact model, remaining free
allowance and hard-stop behavior before configuring and authorizing it.
Use the existing secure configuration for the key, model, free billing
classification and provider allowlist. Never print the key.

After those checks, run only the chosen command from the project root in
Windows PowerShell.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase685_alternative_smoke --provider groq --execute --confirm-current-free-tier
```

For an independently verified Gemini account, use this command instead.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase685_alternative_smoke --provider gemini --execute --confirm-current-free-tier
```

The output reports pass, fail or blocked and sanitized attempt metadata.
Each provider has its own exclusive marker in `tmp`. If blocked or interrupted,
review the marker and provider usage. Do not remove the marker or repeat the
request without a separately reviewed authorization. The original FreeModel
marker is never used by this command.

Offline verification passed 71 tests with two warnings, including mocked
Groq and Gemini responses, HTTP 503 classification, cooldown and recovery,
and configuration rejection. These are local contract tests. No live
inference or hosted writes were performed, and alternative model accuracy
remains unverified. Phase 9.6 remains unstarted.
