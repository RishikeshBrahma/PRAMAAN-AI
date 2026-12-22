# Phase 6.8.4 manual hosted verification

Run from the project root in your normal authorized Windows PowerShell session.
The script uses the existing observability environment and credentials. It does
not print keys, call inference providers or run hosted evaluations.

## Eligibility and authorization

The user reported Free for Hacktivators and a visible `pramaan-ai` Observe
project. The dashboard previously displayed 50,000 free tracing events and
50 GB storage. The [pricing reference](https://docs.futureagi.com/docs/billing/reference/pricing)
and [billing concepts](https://docs.futureagi.com/docs/billing/concepts/what-you-are-billed-for)
describe a Developer hard cap, one-time credits, 1 GB/month Observe ingest
and 1 GB kept files. These meters do not directly correspond to the dashboard.
The public rate card does not establish a workspace-specific CSV import fee.

Before either write, confirm with the workspace billing view or Future AGI
support that the specific operation is free and hard-capped for this workspace.
Confirm the configured key belongs to Hacktivators / Default Workspace.
Do not use the confirmation flags if this remains uncertain. Do not upgrade,
add payment details, enable billing or run evaluations.

Record the current total, trace ingest and storage/kept-file usage before and
after **each** write in the local billing log described below. Allow for usage
reporting delays and stop if the displayed amounts change unexpectedly.

## Commands

```powershell
$env:PYTHONPATH = 'backend'
$python = '.\.venv-observability\Scripts\python.exe'
& $python -m evaluation.future_agi.manual_hosted
```

The default is read-only preflight. It verifies the local CSV hash, reads the
project and checks for the named dataset. A successful preflight does not prove
write permissions or free eligibility.

After confirming trace-specific free eligibility and workspace identity, record
the before usage and run the single trace attempt.

```powershell
& $python -m evaluation.future_agi.manual_hosted trace --authorize trace --confirm-workspace --confirm-free
& $python -m evaluation.future_agi.manual_hosted verify-trace
```

Record after usage and check Observe → `pramaan-ai` for the returned trace ID,
the `workflow.execute` span, and the sanitized outcome. The SDK flush request
alone cannot establish delivery. If visibility is false, repeat only the
read-only verification after ingestion delay. The SDK does not expose its HTTP
status through this integration. Its exporter may retry delivery of the same
trace internally. The local marker prevents creating another logical trace.

After confirming import-specific free eligibility, record before usage and run
the import once.

```powershell
& $python -m evaluation.future_agi.manual_hosted import --authorize dataset --confirm-workspace --confirm-free
& $python -m evaluation.future_agi.manual_hosted verify-dataset
```

Record after usage and inspect Dataset → `PRAMAAN-synthetic-v1.0.0`. Import is
asynchronous. Repeat only `verify-dataset` while processing. It compares all
50 case IDs and all CSV fields, decoding JSON columns for comparison. Unknown
column mappings fail closed. If the API returns a different schema, inspect
the dashboard or export for manual comparison. A queued upload is unverified.

## Receipts and recovery

Sanitized local attempt receipts are kept in `tmp/phase684-hosted/`. The
script prints HTTP status codes and IDs, never response bodies or credentials.
Preserve this directory. A failed or interrupted write may have reached the
server. Check the dashboard and read-only verification before any recovery.
The fixed dataset name and exclusive local marker prevent repeat creation under
normal execution. Do not remove markers to retry an ambiguous submission.

Keep a local billing log with the following fields for each operation.

| Operation | Time and workspace | Free eligibility evidence | Total before/after | Trace usage before/after | Storage before/after |
| --- | --- | --- | --- | --- | --- |
| Trace | | | | | |
| Dataset | | | | | |

The confirmation flags are operator attestations. The API does not provide
independent billing proof to this script. Do not declare hosted success until
the trace is visible, the dataset is verified and billing has been reviewed.
