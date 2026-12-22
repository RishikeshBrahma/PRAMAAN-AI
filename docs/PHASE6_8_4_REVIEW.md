# Phase 6.8.4 — Live inference and hosted validation

## Outcome

Partial completion. The local dataset and regression checks passed. One bounded FreeModel extraction attempt returned no usable output. Speech, hosted dataset import and hosted trace delivery remain blocked. No accuracy estimate can be derived. Phase 9.6 has not started.

## Zero-cost checks

Read-only Future AGI dashboard inspection on 22 December 2026 showed Free in Default Workspace. No billing settings were changed. The same values were displayed before and after the checks.

| Meter | Before | After |
| --- | ---: | ---: |
| Current-period total | $0 | $0 |
| Trace events | 0 / 50,000 | 0 / 50,000 |
| AI credits | 0 / 2,000 | 0 / 2,000 |
| Gateway requests | 0 / 100,000 | 0 / 100,000 |
| Storage | ~0.000002 / 50 GB | ~0.000002 / 50 GB |

The dashboard displayed the December 1–31 period. The [official pricing page](https://docs.futureagi.com/docs/billing/reference/pricing) describes a hard-capped Developer plan and 1 GB free Observe ingest. The [billing overview](https://docs.futureagi.com/docs/billing) describes different plan names and metered surfaces. These descriptions do not establish the exact charges for this workspace's dataset import or trace ingestion. No hosted write was made. No upgrade, credit purchase, spend-limit change or paid evaluation was initiated.

| Provider | Configured model and eligibility | Decision |
| --- | --- | --- |
| FreeModel | deepseek-v4.1-flash-1017, listed under the [Free plan](https://freemodel.in/docs/free-plan). Account displayed 0 / 1,000,000 tokens and $0 balance before the attempt, with a token hard stop. The locally configured key matched the displayed free key by suffix. | One synthetic text attempt, one provider, no retry. Post-attempt token usage and balance could not be verified. |
| Sarvam | saaras:v4 speech and bulbul:v3 synthesis in the adapters. [Signup credits](https://docs.sarvam.ai/api/getting-started/pricing) do not establish current account balance. No key or verified allowance available. | Blocked |
| Groq | No configured key or model ID. [Free rate limits](https://console.groq.com/docs/rate-limits) are model and account dependent. | Blocked |
| Gemini | No configured key or model ID. [Pricing](https://ai.google.dev/gemini-api/docs/pricing) varies by model and tier. | Blocked |
| OpenAI | No configured key or model ID. [API pricing](https://openai.com/api/pricing/) does not establish a free account allowance. | Blocked |

ENABLE_PAID_LLM remained false. Production defaults and persisted settings were unchanged. The FreeModel smoke used process-local settings, a memory-only budget, one attempt and disabled hosted tracing. Its degraded outcome does not establish whether a request reached the provider or incurred token usage. No successful response or billed usage was observed. The provider's post-run usage was not independently confirmed.

## Dataset and hosted tracing

The [versioned CSV](../evaluation/future_agi/future-agi-import-v1.0.0.csv) matches all 50 records in the [JSON fixture](../evaluation/future_agi/dataset-v1.0.0.json), including nested inputs, expectations, criteria, mode and version. The [verification receipt](../evaluation/future_agi/hosted-verification-v1.0.0-phase6.8.4.json) records hashes and observed allowance values.

Future AGI documents [file upload](https://docs.futureagi.com/docs/api/datasets/upload-dataset/). Browser file selection failed before upload because the extension lacked file URL access. Authenticated read-only API connection attempts also failed. The hosted schema, record count, version and trace delivery are unverified. No hosted dataset or trace was created and no hosted trace reference is available. No raw evidence or secrets were exported. A local correlation ID in the smoke receipt is not a hosted trace ID.

## Inference results

The [versioned results](../evaluation/future_agi/results-v1.0.0-phase6.8.4.json) retain all 14 case IDs and original expectations.

| Cases | Status | Finding |
| --- | --- | --- |
| multilingual_speech-01 through -10 | 10 blocked | No verified Sarvam allowance or key. No matching local speech voices were installed. |
| observation_extraction-01 | 1 blocked | FreeModel router recorded a degraded attempt in 234.02 ms. No output or token counts returned. |
| observation_extraction-02 through -04 | 3 pending | Held until speech and extraction smoke tests succeed. |

Passed 0, failed 0, blocked 11, pending 3. No real inference accuracy, transcription quality, normalization or attribution metrics are available. The router did not retain the underlying HTTP status or error cause, so the reason for degradation remains unknown. The local correlation reference is `7dac9600-0717-4ace-8a33-f29468fa366c`. The [audio preflight](../evaluation/future_agi/audio-preflight-v1.0.0-phase6.8.4.json) records zero generated assets. The optional local audio preparation script requires installed matching voices and does not substitute text for speech.

## Reliability and regression

The focused offline suite passed 79 tests. Backend regression passed 229 and skipped 14. Frontend tests passed 38. TypeScript, lint and production build passed. Skips include opt-in PostgreSQL, private storage and OCR checks. Offline tests cover router deadlines, quota handling, refusals and observability failure behavior. Live fallback, quota exhaustion and hosted export delivery remain unverified.

## Remaining work

- Establish current workspace-specific charging and hard-stop behavior for dataset storage/import and trace ingestion, then restore approved file selection or authenticated connectivity.
- Verify the FreeModel post-run balance and diagnose the connection failure without exposing credentials or prompts.
- Supply authorized, reproducible synthetic audio and verify the speech provider's current free balance and hard stop.
- Run one speech and one extraction smoke successfully before the remaining cases. Record actual provider usage, latency, checks and hosted delivery evidence.

No migrations, new dependencies, product features, safety policy changes or Phase 9.6 work were introduced.


## Hosted blocker resolution follow-up

### Current workspace and billing

On 22 December, the signed-in dashboard showed Hacktivators, Default Workspace, and Free as the current plan. Plans & Pricing explicitly described Free usage as capped and PAYG as the upgrade path. No billing controls were changed.

| Meter | Before inspection | After refresh |
| --- | --- | --- |
| Current period total | $0 | $0 |
| Tracing events | 0 / 50,000 | 0 / 50,000 |
| Storage | 0.000002 / 50 GB | 0.000002 / 50 GB |
| AI credits | 0 / 2,000 | 0 / 2,000 |
| Gateway requests | 0 / 100,000 | 0 / 100,000 |

The [pricing reference](https://docs.futureagi.com/docs/billing/reference/pricing) and [billing concepts](https://docs.futureagi.com/docs/billing/concepts/what-you-are-billed-for) describe a $0 Developer hard cap, one-time 10 + 10 credits, 1 GB/month shared Observe ingest and 1 GB of kept files. The latter explicitly retires legacy AI credits and per-event Observe pricing. The actual dashboard instead displays Free, 50,000 tracing events and 50 GB storage. These are different meter definitions and cannot be converted reliably. The dashboard is evidence of this organization's displayed plan, while the public documents are evidence of the published hard-cap policy. Neither establishes the API key's organization or an exact dataset-import charge for this workspace. A small synthetic upload appears within either displayed storage allowance, but workspace-specific API eligibility and write authorization remain unverified.

### Independent connectivity and access checks

The installed fi-instrumentation-otel 1.5.2 and OpenTelemetry SDK 1.45.3 were reused for inspection. ENABLE_PAID_LLM was false. FI_API_KEY and FI_SECRET_KEY were both present in application settings. Values were never printed. Presence alone does not validate credentials.

The [read-only diagnostic](../evaluation/future_agi/phase684_connectivity.py) produced the [sanitized receipt](../evaluation/future_agi/connectivity-v1.0.0-phase6.8.4.json). It retained system proxy and certificate controls and did not follow redirects.

| Check | Endpoint | HTTP status | Result |
| --- | --- | --- | --- |
| DNS | api.futureagi.com:443 | Not applicable | socket.gaierror, resolution failed |
| HTTPS and TLS | https://api.futureagi.com/ | None | ConnectionError, TLS unverified |
| Authenticated Observe project list | GET https://api.futureagi.com/tracer/project/list_projects/ | None | ConnectionError, authentication unverified |
| Authenticated dataset list | GET https://api.futureagi.com/model-hub/develops/get-datasets/ | None | ConnectionError, permission unverified |

No HTTP response was received, so no 401, 403 or other status can be inferred. The signed-in dashboard listed the pramaan-ai Observe project. This establishes UI visibility only. API key scope and write permission remain unverified.

### Hosted operations

The [manual tracing guide](https://docs.futureagi.com/docs/observe/features/manual-tracing/set-up-tracing) supports manual OpenTelemetry spans. The existing FutureAgiSink already restricts metadata and uses a bounded batch exporter. The intended OTLP endpoint is POST https://api.futureagi.com/tracer/v1/traces. No trace was submitted or flushed because transport and key scope could not be verified. There is no new hosted trace ID.

The [dataset guide](https://docs.futureagi.com/docs/dataset/guides/create-a-dataset/) supports CSV import. The local version 1.0.0 CSV contains 50 verified synthetic records. No dataset was uploaded in this follow-up. Hosted schema, record count and billing consumption after a write remain unverified.

### Required manual action

- Have the network administrator verify approved DNS resolution and outbound HTTPS access to api.futureagi.com from the application environment. Preserve proxy and TLS verification controls.
- Confirm the configured key pair belongs to Hacktivators / Default Workspace and has access to pramaan-ai and dataset creation. Rotate credentials through the normal authorized process only if necessary.
- Confirm the workspace's applicable free meters and hard stop with Future AGI if the dashboard and documentation remain inconsistent. Do not upgrade or add payment details.
- Once read-only authentication succeeds and free eligibility is confirmed, send one sanitized deterministic trace, flush and verify its ID in the project. Then import the CSV and verify all 50 records and refreshed consumption. Avoid retries after an ambiguous submission until the dashboard has been checked.

No LLM or speech calls, hosted evaluations, migrations, dependency installations, billing changes or Phase 9.6 work occurred in this follow-up.


## Final hosted verification attempt

The user supplied successful manual Windows diagnostics for DNS, TCP 443, HTTPS (302 to /docs/) and an unauthenticated Python GET (401). The 401 demonstrates an HTTP response and does not establish the validity of configured credentials. The user also confirmed the Hacktivators Free plan and visible pramaan-ai project.

In the backend execution context, the installed SDK remains fi-instrumentation-otel 1.5.2 with OpenTelemetry 1.45.3. The SDK resolves the API base to https://api.futureagi.com and HTTP export to https://api.futureagi.com/tracer/v1/traces. The official [OTLP reference](https://docs.futureagi.com/docs/api/observability/otlp-ingestion) lists the tracer-prefixed path as equivalent to /v1/traces. ENABLE_PAID_LLM remains false and both credentials are present locally.

The backend read-only check again returned DNS gaierror and requests ConnectionError for the API root, project list and dataset list. No HTTP status was returned. Authentication, workspace association and write permission could not be established. The host results and backend results point to an execution-context network restriction. The precise enforcement mechanism remains unverified.

No trace was sent and no dataset was uploaded. Operation-specific free eligibility and post-operation billing could not be measured. See the [final verification receipt](../evaluation/future_agi/hosted-final-verification-v1.0.0-phase6.8.4.json). No hosted write was retried.

From a normal authorized PowerShell session at the project root, run the read-only authenticated check with the existing environment

```powershell
$env:PYTHONPATH = 'backend'
.\.venv-observability\Scripts\python.exe -c "import json; from evaluation.future_agi.phase684_connectivity import check; print(json.dumps(check(), indent=2))"
```

This command performs GET requests only and prints sanitized status. If the project and dataset reads succeed, confirm the key's workspace and applicable free meters before any write. Send one deterministic sanitized trace, verify its actual visibility, then upload and verify the 50-row CSV only if the applicable free allowance is confirmed. Record billing before and after each operation. Do not disable sandbox, proxy or TLS protections.


## Manual hosted execution preparation

The user reported successful Windows PowerShell read-only authentication.
DNS resolved, HTTPS returned 302 with verified TLS, project listing returned
200 with one matching Observe project, and dataset listing returned 200.
These are user-reported host results. The Codex execution context remains
network-restricted.

The [manual workflow](FUTURE_AGI_MANUAL_HOSTED_VERIFICATION.md) provides
read-only preflight, a single deterministic trace, trace verification,
synthetic dataset import and dataset verification. The
[preparation receipt](../evaluation/future_agi/hosted-manual-preparation-v1.0.0-phase6.8.4.json)
records the reported results and local checks. The standalone
[script](../evaluation/future_agi/manual_hosted.py) requires explicit workspace
and operation-specific free eligibility attestations before any write.
Existing project association and dataset name are checked. Durable local
markers prevent accidental repeat writes after ambiguous failures.

The official pricing reference describes a hard-capped Developer plan with
1 GB/month Observe ingest and 1 GB kept files. The previously inspected Free
dashboard displayed 50,000 tracing events and 50 GB storage. The meters differ,
and the published documentation does not establish this workspace's exact
import tariff. Confirm both operations individually with the billing view or
Future AGI before using the write flags.

Local verification passed 14 tests using mocked HTTP responses and an
in-memory OpenTelemetry exporter. No hosted operations were performed during
preparation. Trace visibility, dataset integrity, operation-specific billing
and after-write usage remain pending manual execution. The SDK does not expose
an HTTP status through the existing sink, so the trace receipt records the ID
and flush request and requires hosted visibility verification.

Phase 9.6 remains unstarted.

## Hosted API contract correction

The user reported HTTP 400 for trace listing and dataset upload. The original
response bodies were not retained, so the upload's specific validation failure
is unknown. The multipart fields already matched the published upload guide.
The session-list contract accepts project_id or session_id and does not
document trace_ids. The corrected verifier retrieves the existing trace through
GET /tracer/trace/{id}/ with project_id. It checks the returned trace identity.
No new trace can be sent by this phase's script.

The [trace detail contract](https://docs.futureagi.com/reference/rest/futureagi/tracer/tracer_trace_read)
and [session list schema](https://docs.futureagi.com/reference/rest/futureagi/tracer/tracer_trace_list_traces_of_session)
were checked against the published API reference. The
[upload contract](https://docs.futureagi.com/docs/api/datasets/upload-dataset/)
requires multipart file and supports optional new_dataset_name. The unchanged
CSV has 50 records and the pinned SHA-256. The installed fi-instrumentation-otel
1.5.2 provides tracing, and no Future AGI management client was installed.

HTTP failures now retain the method, endpoint, status, safe request ID,
recognized validation field names and classified error messages. Arbitrary
response text is omitted to prevent credential or evidence disclosure.
The script never retries HTTP 400. Fourteen local mocked tests passed.
Hosted trace visibility and import remain unverified.

Run read-only verification first in Windows PowerShell from the project root.

~~~powershell
$env:PYTHONPATH = 'backend'
\.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.manual_hosted verify-trace
\.\.venv-observability\Scripts\python.exe -m evaluation.future_agi.manual_hosted verify-dataset
~~~

Inspect the sanitized HTTP diagnostics before considering another import.
Preserve the existing attempt receipt. It intentionally blocks repeat uploads
after the HTTP 400. Any recovery requires manual review of the remote dataset
and the original attempt receipt. No hosted writes were made in this correction.


## Final hosted reconciliation

The user verified trace ingestion and retrieval from Windows. Trace
`eb80d2da7828429c9199a364904f953e` was retrieved with HTTP 200 in project
`157c4b3d-4714-4cd6-9fc9-4155cdef4be8`.

The user verified dataset `PRAMAAN-synthetic-v1.0.0`,
`4b5d4238-7a08-46b0-93da-a7b6dd5b082f`. Listing and table requests returned
HTTP 200. All 50 records matched with zero mismatches. The manual upload and
name reconciliation are user-executed. See the
[reconciliation receipt](../evaluation/future_agi/hosted-reconciliation-v1.0.0-phase6.8.4.json).
Historical failure receipts and original fixtures remain unchanged.

Hosted observability and dataset integrity are verified by the user. Current
billing verification remains pending user evidence. No further hosted writes
were performed during reconciliation.

### Remaining inference blockers

| Cases | Status |
| --- | --- |
| 10 multilingual speech | Blocked by unverified speech allowance and audio availability |
| 1 observation extraction | Blocked after degraded provider attempt |
| 3 observation extraction | Pending successful smoke tests |

No real inference cases passed. Hosted tracing and dataset verification do not
establish model accuracy. Local offline regression passed 37 tests with two
warnings. Phase 9.6 remains unstarted.
