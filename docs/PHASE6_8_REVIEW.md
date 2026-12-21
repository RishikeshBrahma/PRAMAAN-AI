# Phase 6.8 review

## Result

Local verification passed. Hosted ingestion remains unverified. Both Future AGI credential settings were present, and Git ignores the root `.env` with no tracked entry. No credential values were displayed. The dashboard required sign-in, so the workspace plan, remaining allowance and overage settings could not be verified. Public pricing alone cannot confirm free eligibility. No hosted telemetry, live model calls or paid evaluations were sent.

## Implementation

The existing optional SDK integration now records workflow and node spans alongside provider attempts, fallback reasons and structured validation outcomes. FreeModel is included in the existing allowlist. Workflow invocation uses a generated correlation UUID and nested spans. Routing, workflow decisions, database schemas and frontend behavior remain unchanged.

Manual attributes use fixed allowlists, generated UUIDs, model fingerprints and bounded numeric values. Exception text and raw payloads are excluded. The hosted exporter uses the existing bounded batch configuration. Export failures are best effort and cannot change workflow decisions. The optional environment is excluded from Git.

## Verification

| Check | Result |
| --- | --- |
| SDK | fi-instrumentation-otel 1.5.2, OpenTelemetry SDK 1.45.3 |
| Focused tests | 32 passed, 2 warnings |
| Backend regression | 187 passed, 13 skipped, 2 warnings |
| Local correlation UUID | `e5fabe62-772f-4e86-a9dc-c5539f0442b6` |
| Hosted ingestion and dashboard | Not verified, billing eligibility unknown |
| Sanitization | Synthetic payload markers absent from span attributes and events |
| Local HTTP median | 4.688 ms disabled, 5.244 ms in-memory tracing, 30 requests each |
| Local overhead | 0.556 ms median difference |

The correlation UUID above belongs to an in-memory trace and will not appear in the dashboard. Timing is a local synthetic measurement and does not include hosted export or establish production latency.

Focused checks exercised missing credentials, an unapproved destination, sensitive attribute filtering, sink initialization and export failures, simulated HTTP 401, 429, 503 and timeout, mock provider fallback including FreeModel, workflow interruption, and trace parentage. Export transport was replaced with an offline session. The full suite used mock authentication and memory persistence. Opt-in PostgreSQL, Supabase storage and local OCR checks were skipped.

Commands used the isolated observability environment with mock mode and live, paid and hosted flags disabled.

```powershell
.\.venv-observability\Scripts\python.exe -m pytest backend/tests/unit/test_phase68.py backend/tests/unit/test_phase62.py backend/tests/api/test_workflow.py -q -s
.\.venv-observability\Scripts\python.exe -m pytest backend/tests -q
```

## Remaining verification at the end of Phase 6.8

An authorized workspace operator must confirm free eligibility, overage billing and retention before any hosted smoke test. After a bounded synthetic export is authorized, follow the [integration guide](FUTURE_AGI_INTEGRATION.md) to locate the hosted correlation UUID in the `pramaan-ai` project. Restore `ENABLE_FUTURE_AGI=false` after testing. The current root configuration remains disabled.

At that stage hosted delivery and dashboard visibility were unverified. Batch queues can drop spans and diagnostics are process-local. Phase 6.8.1 records the subsequent hosted check below.

## Phase 6.8.1 hosted verification

### Billing verification

The owner confirmed the Free plan for December 1–31, 2026, $0 current charges, 0 tracing events consumed and 50,000 events remaining. The dashboard also showed 2,000 AI credits, 100,000 gateway requests and 50 GB storage remaining. These are the owner's pre-test readings.

The [official pricing page](https://docs.futureagi.com/docs/billing/reference/pricing) matches the event-based Free plan and lists usage beyond the allowance as blocked. The [plan-management guide](https://docs.futureagi.com/docs/billing/guides/manage-your-plan) states that Free meter calls are refused until the next period after exhaustion, with billing beyond allowance requiring an explicit upgrade to Pay-as-you-go. No plan change was made.

### Hosted smoke test

| Check | Actual result |
| --- | --- |
| SDK | 1.5.2 |
| Synthetic workflows | 1, using mock inference and injected fallback |
| OpenTelemetry trace ID | `eb4557c5164a441faf3599626c0d8137` |
| Workflow correlation UUID | `b527601b-83f7-463c-aa7d-122539a04105` |
| Export | One HTTP request, 200, zero rejected spans |
| Volume | 8 spans, zero span events, 1,955 protobuf bytes |
| Export latency | 2,978.52 ms including network and TLS |
| Remote verification | Observe span list returned all 8 spans matching the trace ID |
| Remote span names | `workflow.execute`, `workflow.node`, `ai.extraction`, `ai.attempt` |
| Sanitization | Allowlisted attributes, no span events or links, synthetic marker and credential values absent from serialized payload |

The export used a single-attempt HTTP transport with retries and redirects disabled. Credentials were sent only as authentication headers. No inference, evaluations, simulations or gateway calls were made. The temporary enabled setting existed in the smoke-test process only. The root `.env` remains disabled.

The direct trace-detail lookup returned 404, while the supported observation-span list confirmed the exact trace ID and all eight spans. Dashboard UI visibility was not independently inspected. The server's event billing count and final charges were not read back.
