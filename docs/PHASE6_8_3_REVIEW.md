# Phase 6.8.3 review

22 December 2026

## Outcome

The local synthetic baseline now passes 36 of 36 executable cases. Fourteen cases remain pending real inference. Phase 9.6 has not started.

## Root cause and correction

In missing_evidence-04, the rectangle field requires an image source. Both dimensions have confirmed text observations. The graph correctly emits source_required and excludes length from canonical evidence. The existing ask_length action permits missing, invalid and context_clarification issues, so the planner previously found no eligible action and escalated.

The planner now reuses the existing ask action for a field explicitly requiring an image when the registered task policy permits images. It supplies a clear-image instruction. Role, prerequisites and retry limits still apply. Conflicting issues on that field or an unrecognized issue prevent this recovery path. Mandatory safety, authorization, privacy and irrecoverable conditions escalate before candidate selection. Existing access checks remain in force.

Poor images cannot be recorded as observations. The service now counts distinct retained poor image uploads for their selected fields since the last confirmed revision. It recomputes the next action after a poor upload. Duplicate content does not consume another retry. Two failed collections exhaust the existing retry budget. Invalid observations cannot be offered for confirmation. Source references and immutable revisions remain intact.

## Before and after

| Decision | Phase 6.8.2 | Phase 6.8.3 |
| --- | --- | --- |
| Missing required image | Escalate | Ask for length with a clear image |
| Image confirmed | Not reached in failed case | Source requirement satisfied |
| Two distinct poor uploads | Not counted by the planner | Escalate |
| Contradictory image observations | Confirm | Confirm |
| Mandatory review condition | Escalate | Escalate |

## Evaluation

The [original dataset](../evaluation/future_agi/dataset-v1.0.0.json), [original results](../evaluation/future_agi/results-v1.0.0.json) and [original comparison](../evaluation/future_agi/comparison-v1.0.0.json) remain unchanged. The runner writes separate [phase results](../evaluation/future_agi/results-v1.0.0-phase6.8.3.json) and [comparison](../evaluation/future_agi/comparison-v1.0.0-phase6.8.3.json). Reference expectations were unchanged.

| Metric | Adaptive before | Adaptive after | Static checklist after |
| --- | ---: | ---: | ---: |
| Missing fields, positive cases | 2/2 | 2/2 | 2/2 |
| Missing image source | 1/1 | 1/1 | 0/1 |
| Contradictions, positive cases | 2/2 | 2/2 | 0/2 |
| Correct next action | 11/12 | 12/12 | 6/12 |
| Correct readiness decision | 12/12 | 12/12 | 7/12 |
| Premature readiness | 0/9 | 0/9 | 5/9 |
| Unnecessary collection requests | 0/5 | 0/6 | 1/4 |
| Source integrity, nonempty histories | 11/11 | 11/11 | 11/11 |
| Median local decision latency | 0.20150 ms | 0.23490 ms | 0.01290 ms |

Timing uses 15 calls per snapshot after warm-up. The comparison covers 12 single-decision snapshots. Latencies vary by machine and exclude network and persistence. The runner passed 26 deterministic and 10 mock-adapter cases. Ten speech and four extraction cases remain pending. The small synthetic sample cannot establish field accuracy or eventual completion rates.

## Verification

| Check | Result |
| --- | --- |
| Focused phase 6.8.3 tests | 11 passed |
| Standard backend regression | 221 passed, 22 skipped |
| Optional SDK backend regression | 229 passed, 14 skipped |
| Frontend tests | 38 passed |
| TypeScript, lint, production build | Passed |

Common skips cover opt-in OCR, PostgreSQL and hosted storage checks. Eight additional standard-environment skips require the optional tracing SDK. No database migration or hosted evaluation was run. The frontend was unchanged.

## Future AGI allowance

Read-only organization billing inspection on 22 December showed Hacktivators, Free, $0 current-period total and 0 of 50,000 tracing events for 1–31 December. The dashboard showed 0 of 2,000 AI credits, 0 of 100,000 gateway requests and approximately 0.000002 GB of storage against 50 GB free. The simulation credits-per-run field showed no limit. An explicit tracing overage hard stop and exact invoice charges were not visible in the billing view. The workspace menu showed Default Workspace. No billing settings were changed.

## Remaining limitations

- Hosted import, hosted trace delivery and real inference remain unverified for this phase.
- Image quality is a local heuristic. The retry count uses retained evidence metadata and resets after a newer confirmed observation.
- Recovery covers fields requiring image alone. Mixed required modalities and tasks without an existing authorized ask action retain existing behavior.
- Existing quality and PostgreSQL persistence paths were covered locally where available. Opt-in database checks remain pending.
- No paid requests, live inference, new dependencies or Phase 9.6 work were introduced.
