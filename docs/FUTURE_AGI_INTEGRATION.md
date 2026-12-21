# Future AGI observability

Future AGI is an optional metadata-only tracing destination. It has no authority over routing, validation or workflow state. `ENABLE_FUTURE_AGI=false` remains the default. The application uses manual spans without automatic instrumentation or hosted evaluations.

## Local setup

The core environment does not include the optional SDK. Install the combined lock in a separate Python 3.11 environment from the repository root.

```powershell
python -m venv .venv-observability
uv pip install --python .venv-observability/Scripts/python.exe -r backend/requirements-observability.lock.txt
```

The lock includes `fi-instrumentation-otel==1.5.2` and a compatible OpenTelemetry version below 1.46. Keep `FI_API_KEY` and `FI_SECRET_KEY` in the local environment or a secret manager. Never commit `.env`. The adapter accepts the default Future AGI HTTPS destination and project `pramaan-ai`.

## Data and behavior

Manual spans cover workflow execution and nodes, extraction, provider attempts, image and document processing, and deterministic intelligence evaluation. Provider metadata includes FreeModel, selection and fallback reasons, validation outcomes, latency and available usage. Workflow spans record completion or interruption. A generated UUID identifies each workflow invocation. Extraction has its own generated correlation ID. Nested spans share the OpenTelemetry trace context.

Attributes are restricted to approved enum values, UUIDs, model fingerprints and bounded numeric metrics. Prompts, responses, source identifiers, evidence, personal information, credentials and exception text are excluded. Unknown costs remain null. Model fingerprints require local configuration to identify a model. The graph disables LangSmith tracing for its invocation.

Initialization and span failures are best effort. The SDK batches exports with a bounded queue and timeout. Spans can be dropped. A configured status does not prove hosted ingestion. Administrator diagnostics are process-local and retain at most 100 reports.

## Hosted verification

Check Settings → Plans & Pricing, Usage Summary and Billing with the workspace owner before any export. The event-based Free plan documentation says usage beyond an allowance is blocked until reset. Pay-as-you-go requires an explicit upgrade. The workspace must actually be on Free with allowance remaining.

For Phase 6.8.1, the owner reported Free, December 1–31, 2026, $0 charges, 0 tracing events consumed, 50,000 events, 2,000 AI credits, 100,000 gateway requests and 50 GB storage remaining. These were pre-test readings. The [review](PHASE6_8_REVIEW.md) records the single hosted smoke test and remote span verification.

The opt-in `app.devtools.verify_future_agi` utility uses the existing SDK with an in-memory collector, caps the batch at 50 spans and sends one OTLP request with retries and redirects disabled. Its attempt receipt in ignored `tmp/phase681-export-attempt.json` prevents a second export. The enabled setting is scoped to the test process. Use mock inference with live and paid flags disabled. The read-only `--verify-existing` mode checks stored spans without sending telemetry.

In the dashboard, open Observe → Tracing and select `pramaan-ai`. Find the OpenTelemetry trace ID in the review and inspect its workflow and provider spans. The application correlation UUID is a separate attribute. The direct trace-detail API returned 404 during this check, while the span-list API returned all eight matching spans. Dashboard UI visibility remains unverified.

## References

- [Tracing setup](https://docs.futureagi.com/docs/sdk/tracing/set-up-tracing)
- [Registration](https://docs.futureagi.com/docs/sdk/tracing/register)
- [Trace configuration](https://docs.futureagi.com/docs/sdk/tracing/trace-config)
- [Pricing](https://docs.futureagi.com/docs/billing/reference/pricing)
- [Manage your plan](https://docs.futureagi.com/docs/billing/guides/manage-your-plan)
- [Observation span list](https://docs.futureagi.com/docs/api/observability/list-spans)
