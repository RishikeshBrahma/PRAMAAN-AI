# Phase 7 — Stateful workflow orchestration

## Scope and design

The [gap analysis](PHASE7_GAP_ANALYSIS.md) found that the existing services already
own extraction, validation, authorization, provider fallback and persistence. The
missing layer was a common event entry point and deterministic outcome routing.
The new LangGraph workflow loads the authorized session, dispatches one event,
refreshes the session and returns an outcome. The API and console use existing
services. No agent, rule generator or independent provider router was added.

The [workflow diagram and API guide](../PRAMAAN_Codex_Implementation_Pack/docs/AI_WORKFLOW.md)
describe the event lifecycle. The new route is additive. Existing routes and
PostgreSQL tables remain in place. Existing idempotency and audit records are used
for mutating events. A worker may explicitly request escalation with a revision
and a supported reason. Reviewers and supervisors retain read access according to
assignment. No professional approval or submission is performed.

PostgreSQL already stores the authoritative session, immutable observations and
snapshots. A LangGraph checkpointer would duplicate state and create a separate
commit boundary. Recovery instead reloads the session and replays recorded
idempotent results. The graph runs once per event with a recursion limit and a
cooperative deadline. Human interruption ends the event at a boundary and does
not create a persistent lock.

The workflow disables LangSmith tracing and suppresses hosted exports through the
existing observability interface for the invocation. No live provider requests,
paid requests or hosted traces were made. AI mode remained mock and paid execution
was disabled.

## Verification

The [PostgreSQL results](../evaluation/phase7_postgres_results.json) record an
isolated loopback cluster with the existing migrations, two application
processes and synthetic file storage. The first process stopped with a conflict.
The second replayed an interruption, resumed from the stored revision, resolved
the conflict through human confirmation and completed the task. The fixture also
checked duplicate uploads, unreadable evidence, concurrent writes, immutable
history, assignment access and persisted provider health.

| Stage | Requests | Median ms | p95 ms | Mock provider attempts |
| --- | ---: | ---: | ---: | ---: |
| Before restart | 41 | 11.84 | 44.01 | 2 |
| After restart | 29 | 17.78 | 67.25 | 1 |

An additional injected quota probe was skipped after restart without a repeat
provider attempt. The existing provider failure tests cover rate limits, quota,
authentication, timeout and unavailable providers. New workflow tests cover
fallback, failure, role checks, concurrent idempotency, execution limits,
interruption and suppression of hosted tracing.

The final isolated backend regression passed 153 tests with 4 skipped. Two restart tests were
opt-in and were exercised by the standalone cluster run. Private Supabase
Storage and the optional Future AGI SDK were skipped in that environment.
Local English Tesseract tests ran. All 12 Streamlit tests passed using mocked
HTTP responses. The OpenAPI document passed the OpenAPI specification validator
and contract tests. The dependency consistency check passed. LangGraph emitted
one upstream pending-deprecation warning on import.

## Baseline comparison

The [comparison output](../evaluation/phase7_comparison.json) runs the same
Phase 6.6 synthetic scenario five times per path with in-memory repositories.
Both paths completed all five runs, with 4/4 scripted extraction matches per run,
2 true positives and 3 true negatives for contradiction checks, 5/5 exact
mandatory-field checks, and 3 mock provider attempts per run.

| Path | Median whole scenario ms | Additional orchestration |
| --- | ---: | --- |
| Direct Phase 6.6 services | 306.61 | None |
| Phase 7 workflow | 296.69 | 18 graph nodes including start and end, 29 edges |

Runs were sequential, with the direct path first. Local timing varied substantially
and includes test-client overhead. These measurements establish fixture parity
and provide a local cost observation. They do not establish a speed improvement,
production latency or real model accuracy. The graph adds routing and event
handling while the intelligence calculations remain shared.

## Reproduce

From the repository root with the backend environment active

```powershell
.venv/Scripts/python.exe evaluation/multimodal_readiness.py --postgres-bin "C:/Program Files/PostgreSQL/17/bin" --workflow --regression
.venv/Scripts/python.exe evaluation/workflow_comparison.py --runs 5 --output evaluation/phase7_comparison.json
test_ui/.venv/Scripts/python.exe -m unittest discover -s test_ui/tests -v
```

The cluster command creates and removes its own temporary PostgreSQL cluster.
Set `RUN_LOCAL_OCR_TESTS=1`, `TESSERACT_EXECUTABLE` and
`TESSERACT_DATA_DIR` for the optional local OCR tests. Keep live AI, paid
execution and hosted tracing disabled.

## Limitations and readiness

The workflow provides a bounded event interface. It cannot cancel an already
running synchronous database or native OCR operation. An event finishing after
the deadline retains its result for idempotent replay. Provider failure returns
an interrupted outcome. A new key is required for a deliberate retry. Existing
provider and database timeouts remain important.

The session and idempotency stores may retain extracted content under existing
database access controls. Production retention and access policies require
review. The fixture uses scripted speech and image extraction, synthetic
evidence and a test-only file store. Live language quality, provider behavior,
private hosted storage, real browser capture and hosted tracing were not tested.
The optional SDK remains separately verifiable.

Phase 7 is ready for further integration testing. Official organizer task
definitions, representative multilingual and noisy evidence evaluation,
deployment verification, and formal expert review and dossier generation remain
open. No Phase 8 or React work was performed.
