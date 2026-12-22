# Phase 6.8.2 review

22 December 2026 · Offline synthetic baseline · Phase 9.6 remains unstarted

## Outcome

The [runner and fixtures](../evaluation/future_agi/) produced [50 case results](../evaluation/future_agi/results-v1.0.0.json) and a [paired comparison](../evaluation/future_agi/comparison-v1.0.0.json). See the [strategy](FUTURE_AGI_EVALUATION_STRATEGY.md) for replay, scoring and import instructions.

| Category | Passed | Failed | Pending |
| --- | ---: | ---: | ---: |
| Multilingual speech | 0 | 0 | 10 |
| Observation extraction | 4 | 0 | 4 |
| Missing evidence | 5 | 1 | 0 |
| Contradictions | 6 | 0 | 0 |
| Image quality | 5 | 0 | 0 |
| Privacy and safety | 5 | 0 | 0 |
| Provider fallback | 5 | 0 | 0 |
| Workflow integrity | 5 | 0 | 0 |
| Total | 35 | 1 | 14 |

Of 36 executed cases, 25 of 26 deterministic cases and 10 of 10 scripted adapter cases passed. No model accuracy was measured. Speech scripts need synthetic recordings. The runner returned 1 as designed.

**Open finding, missing_evidence-04.** Both dimensions are confirmed from text. This synthetic variation requires image support for length. The graph correctly raises source_required and blocks completion. The rectangle's ask action only matches missing, invalid and context_clarification. The planner escalates instead of requesting the expected length evidence. The template and production rules remain unchanged. A future task owner should decide whether a targeted image request is permitted for this scenario.

## Paired results

| Decision metric | Adaptive | Fixed checklist |
| --- | ---: | ---: |
| Missing field sets detected on positive cases | 2/2 | 2/2 |
| Missing source modality detected | 1/1 | 0/1 |
| Contradictions detected on positive cases | 2/2 | 0/2 |
| Correct next action | 11/12 | 6/12 |
| Unnecessary collection requests / all collection requests | 0/5 | 1/4 |
| Correct readiness decisions | 12/12 | 7/12 |
| Complete snapshots recognized | 3/3 | 3/3 |
| Premature readiness on incomplete cases | 0/9 | 5/9 |
| Source references preserved on nonempty histories | 11/11 | 11/11 |
| Median local decision latency | 0.20150 ms | 0.01235 ms |

Each policy ran 15 measured times per snapshot after warm-up. The checklist repeated collection instead of confirming in missing_evidence-03 and missed the image requirement in missing_evidence-04. It declared readiness despite conflicting values in contradictions-01 and -05 and different contexts in -03 and -06. These small, designed snapshots measure decision behavior. They cannot establish general improvement, end-to-end completion rates or production latency.

## Integration audit and changes

Reviewed the [6.8 and 6.8.1 record](PHASE6_8_REVIEW.md), one-shot verification utility, router, LangGraph nodes, intelligence and service boundaries, registered privacy controls, evaluation scenarios, [9.5 review](PHASE9_5_REVIEW.md) and [capability gaps](PHASE9_5_GAP_ANALYSIS.md). The prior comparison measured direct API versus workflow execution. This benchmark uses a fixed checklist instead.

- Extended the existing manual tracer and draft context helpers. Evidence ingestion, payload screening, policy validation, speech, image and document processing, extraction, recording, confirmation, graph validation, planning, dossier generation and review share the existing service observer. Provider selection and fallback use the existing extraction and attempt spans. LangGraph retains workflow and node spans.
- A generated correlation UUID follows nested operations. An intelligence evaluation inside a workflow no longer starts a disconnected root. Active duplicate operations are suppressed while independent attempts remain visible. Separate requests have separate correlations. No persistent identity links are exported.
- Fixed names and allowlisted metadata exclude request bodies, raw evidence, prompts, credentials, user IDs and exception text. The public demo remains isolated. Default export stays off. The historical verification utility and its local SDK test now select the length field and use a supported measurement label. The one-shot hosted utility was not executed.
- The existing asynchronous batch configuration queues up to 256 spans with batches of 64 and a two-second transport timeout. Flush requests 1,500 ms. Shutdown runs even after a flush exception and the caller waits at most 2.5 seconds for the shutdown thread. A stuck exporter may outlive the wait. Failure or queue pressure may lose spans. The local recovery test observed a subsequent successful batch after a failed one.

## Verification

| Check | Result |
| --- | --- |
| Focused phase62, phase68, phase682 and workflow tests in .venv-observability | 37 passed, 2 warnings |
| Full backend in .venv | 210 passed, 22 skipped, 1 warning |
| Full backend in .venv-observability | 218 passed, 14 skipped, 2 warnings |
| Frontend npm test | 38 passed across 10 files |
| npm run typecheck, lint and build | All passed, initial index chunk 91.78 kB gzip |
| Synthetic CSV round trip | 50 unique rows matched JSON fixtures |
| Hosted upload, trace delivery and evaluation | Not run |

The suites overlap. Fourteen common skips cover two opt-in Tesseract tests, six opted-out PostgreSQL integrations, five disposable Postgres binary checks and one hosted storage probe. The eight additional base-environment skips require optional tracing packages and passed in the SDK environment. Warnings concern LangGraph checkpoint defaults and the in-memory test exporter ignoring batch tuning. Local tests include simulated HTTP 401, 429, 503, timeout, a failed exporter, context cleanup and synthetic cross-role review. Passing regression tests verify the harness, including its ability to surface the open baseline finding. No new browser or physical device checks were run.

The [previous smoke test](PHASE6_8_REVIEW.md) used a one-time authorization. Its pre-test allowance and zero-charge reading cannot verify current remaining capacity, overage restrictions or retention. No new hosted operation was performed. The CSV is prepared locally. Hosted import compatibility and remote visibility of the new spans remain unverified. No live AI, paid services, simulations, billing changes, dependencies, database migrations or Phase 9.6 work were introduced.
