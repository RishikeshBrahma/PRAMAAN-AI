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

## Groq request compatibility correction

The user reported HTTP 400 / invalid_request for the GPT-OSS 120B smoke
(516 ms). The receipt does not establish the upstream cause. No raw error
body was retained. The request used Groq's OpenAI-compatible chat endpoint,
system and user messages, max_completion_tokens=2048 and strict json_schema.
No temperature or reasoning parameters were sent.

Groq documents strict schema support for this model, required properties and
closed objects. Its reasoning guide excludes reasoning_format for GPT-OSS.
See the [schema guide](https://console.groq.com/docs/structured-outputs),
[API reference](https://console.groq.com/docs/api-reference) and
[reasoning guide](https://console.groq.com/docs/reasoning).

The Groq wire schema now omits descriptive titles and a redundant integer
branch covered by JSON Schema number. This is a compatibility simplification,
whose effect on the original 400 remains unverified. Local strict validation
and attribution checks remain unchanged. Recognized schema error codes receive
a fixed sanitized classification. Other providers retain their wire schemas.

The original Groq receipt and marker remain untouched. After independently
confirming the current account/model free allowance and hard stop, explicitly
authorize one new attempt from the project root.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase685_groq_v2_smoke --execute --confirm-current-free-tier
```

The new exclusive marker is tmp/phase685-groq-v2-smoke.json. Review usage
and the receipt if interrupted or blocked. Do not repeat the request.
Hosted writes and live inference were not performed during this correction.

## Groq V2 extraction reconciliation

The user-executed V2 receipt reports observation_extraction-01 passed on
openai/gpt-oss-120b with one attempt, 1234.0 ms and no failure detail.
The local receipt structure and reported values were checked. Its SHA-256
and provenance are recorded in
evaluation/future_agi/results/phase685-groq-v2-reconciliation.json.
The receipt does not retain raw output, so semantic correctness cannot be
independently re-evaluated. Historical FreeModel and Groq V1 receipts remain intact.

The remaining real extraction fixtures are 02 Hindi, 03 Odia and 04 Hindi-English
code-mixed. All request length 150 cm with source attribution and schema
compliance. Their original expectations remain unchanged.

The manual runner uses the Groq V2 adapter, one request per case and independent
exclusive started markers. Existing markers or results prevent repeat attempts.
An interrupted started marker requires manual usage review. Do not remove it to
retry. Results are written under
evaluation/future_agi/results/phase685-groq-v2/.
The successful case 01 is excluded. The runner does not independently establish
free-tier eligibility.

After independently confirming the current Groq account and model free allowance
and hard stop, authorize the three remaining requests from the project root.

```powershell
$env:PYTHONPATH = 'backend;.'
.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.phase685_extraction --execute --confirm-current-free-tier
```

Offline verification passed 27 tests with one warning, including mocked
single-attempt execution and marker interruption handling. No live requests
or hosted writes were made during preparation. Cases 02–04 remain pending.
Phase 9.6 remains unstarted.
