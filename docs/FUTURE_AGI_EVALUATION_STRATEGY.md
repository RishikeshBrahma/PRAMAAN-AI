# Future AGI evaluation strategy

Phase 6.8.2 measures decisions on synthetic tasks. It does not measure field accuracy, speech recognition or professional correctness. All operations in the runner are local. The runner has no upload, model or judge mode.

## Reproduce on Windows

From the repository root with the existing Python 3.11 environment, run the following commands. Regeneration replaces the versioned synthetic files. Preserve prior results before rerunning if timing history matters.

~~~powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m evaluation.future_agi.build_dataset
.\.venv\Scripts\python.exe -m evaluation.future_agi.runner
~~~

The runner validates the fixture file against the generator and category counts, writes both reports and exits 1 if any executed case fails. The recorded baseline has one failure. Latencies and route UUIDs vary. Version 1.0.0 uses API 1.1.0 with the phase suffix for identification. Change the dataset version when changing reference answers or input semantics.

| File in evaluation/future_agi | Purpose |
| --- | --- |
| dataset-v1.0.0.json | 50 synthetic reference cases with stable IDs |
| future-agi-import-v1.0.0.csv | UTF-8 fixture-only import with JSON strings for structured cells |
| results-v1.0.0.json | Actual outputs, mode, timing, criteria, versions, failures and local routing IDs |
| comparison-v1.0.0.json | Paired decisions, median times, matching case IDs, denominators and discrepancies |

## Interpretation

- Ten speech scripts and four text extractions await real inference. The scripts cover English, Hindi, Odia and mixed language. No recordings exist. Skipped rows use null output and zero latency as a sentinel. Exclude them from accuracy and timing calculations.
- Four extraction checks send scripted responses through the actual text adapter using HTTPX MockTransport. They check normalization, field and source binding, and malformed schema rejection. Six other mock cases use the real router and in-memory provider health with scripted adapters. The score checks attempt order, response categories, selected provider and terminal outcome, including refusal without fallback.
- The remaining cases use production graph, planner, normalization, image quality, privacy and transition functions. Generated images test current heuristics. Privacy cases check a synthetic contact, a benign note and an unregistered field. Human action guards cover submission and review. No live provider, hosted evaluation or personal evidence is needed.
- Each named criterion checks the applicable expected keys and types. Unknown or missing output keys fail the schema check. Route IDs are local diagnostic UUIDs. They cannot be looked up as hosted OpenTelemetry traces. Pure function cases have no trace ID.

## Paired checklist comparison

Only the 12 missing-evidence and contradiction snapshots have a reference decision for both policies. Both receive the same normalized observations, revisions and source IDs. The fixed checklist checks required fields in template order, retains sources, and asks for the first field without a confirmed value. It does not compare competing values or require specific modalities. This is a deliberately simple presence checklist. Results depend on that choice.

The adaptive arm uses the existing rectangle rules and actions with engine.evaluate and planner.plan_snapshot. One fixture adds a required image to the length field. No action is added to the template. Missing fields and missing source modalities are scored separately. Positive counts require the exact reference field list. Next action matches type and field, including a null action when complete. A collection request counts as unnecessary when its type or field differs from the reference. Confirmation and escalation are excluded from that denominator.

Completion means readiness at that decision point. Report correct decisions, true ready cases and premature readiness separately. Reference integrity compares all input evidence-to-revision pairs to graph edges or retained checklist entries, excluding the empty history. This does not validate original file retrieval. The single-decision benchmark cannot estimate eventual completion after worker responses.

Use one warm-up and 15 timed calls per policy per case, alternating order. Report the median of the 12 per-case medians. Shared input construction, network, persistence, UI and inference are excluded. Per-case runner latency includes fixture setup and scoring and is a separate measure.

## Hosted controls

The official [dataset guide](https://docs.futureagi.com/docs/dataset/guides/create-a-dataset/) and [upload reference](https://docs.futureagi.com/docs/api/datasets/upload-dataset/) support CSV. The local round-trip test checks all seven columns against the canonical fixtures. Hosted parsing is unverified.

Before a future hosted check, verify the specific workspace, current cycle, remaining event and storage allowances, overage controls, retention and authorization for the exact operation. See [plan management](https://docs.futureagi.com/docs/billing/guides/manage-your-plan) and [SDK registration](https://docs.futureagi.com/docs/sdk/tracing/register). If any limit is uncertain, keep the files local. Prior authorization for one smoke test does not cover a new upload. Never reset the one-shot receipt. Any separately authorized import should use only the fixture CSV, verify 50 unique IDs and multilingual text, and stop before running any evaluation or simulation.

Keep hosted tracing disabled in tests and the public demo. Never use a real transcript, evidence file, user identifier or credential as a case. The backend traces fixed operation names, generated IDs and allowlisted metadata only. No model judge or automated approval is part of this process.

## Phase 6.8.3 results

The runner now writes results-v1.0.0-phase6.8.3.json and comparison-v1.0.0-phase6.8.3.json. The original v1.0.0 results remain preserved. See [the remediation review](PHASE6_8_3_REVIEW.md) for the corrected decision and read-only allowance check.
