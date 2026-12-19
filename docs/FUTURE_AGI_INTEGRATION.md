# Future AGI integration

Future AGI is an optional, metadata-only tracing destination. It has no authority over routing, validation or workflow state. The default is `ENABLE_FUTURE_AGI=false`. The application uses manual spans and does not install automatic instrumentation or use hosted evaluation, paid features or Omega.

## Local setup

The core requirements do not include the optional SDK. To use tracing in a separate environment, create a Python 3.11 virtual environment and install the combined lock from the repository root.

```powershell
python -m venv .venv-observability
uv pip install --python .venv-observability/Scripts/python.exe -r backend/requirements-observability.lock.txt
```

The optional lock includes the application dependencies and `fi-instrumentation-otel==1.5.2`. Its OpenTelemetry version differs from the core lock because the SDK requires a version below 1.46. Use the combined lock for this environment. The normal core environment remains unchanged.

Keep `FI_API_KEY` and `FI_SECRET_KEY` in the local environment or a secret manager. Both are secret settings. Enable `ENABLE_FUTURE_AGI=true` only after the operator approves exporting metadata to the hosted service and reviews retention and access policies. The adapter accepts the default Future AGI HTTPS destination only. Leave `AI_MODE=mock` and `ENABLE_PAID_LLM=false` for local testing.

## Data and behavior

Manual spans cover extraction, individual attempts and deterministic intelligence evaluation. Allowed attributes include generated correlation IDs, provider names, model fingerprints, capability, fixed outcome or reason codes, counts, duration and available token or cost values. Raw prompts, evidence, source IDs, credentials, personal data and exception text are excluded. Unknown costs remain null. Model fingerprints cannot establish the exact model name without the local configuration.

SDK initialization and span failures are handled on a best-effort basis. A configured status does not establish successful hosted delivery. Batch export is bounded and may drop spans. The administrator diagnostics endpoint reads registry state without calling providers and shows at most 100 reports from the current process. Reports are not durable or shared between workers.

The optional SDK was exercised with an in-memory exporter using synthetic data. Hosted export, account permissions, pricing and retention have not been verified.

## References

- [Future AGI tracing setup](https://docs.futureagi.com/docs/sdk/tracing/set-up-tracing)
- [Future AGI registration](https://docs.futureagi.com/docs/sdk/tracing/register)
- [Future AGI trace configuration](https://docs.futureagi.com/docs/sdk/tracing/trace-config)
