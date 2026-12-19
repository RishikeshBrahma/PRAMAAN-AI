# Phase 6.6 — Multimodal integration and readiness

## Scope

The synthetic rectangle scenario exercises the existing REST APIs, deterministic intelligence, provider router and persistence. It does not represent an organizer-issued task. No LangGraph, React, report generation, live provider requests or hosted traces were added.

## Reproduce

From the repository root, use the backend Python 3.11 environment and a local PostgreSQL installation. The command creates an isolated temporary loopback cluster, applies the existing migrations, runs two separate application processes, then stops and removes its own temporary cluster. It never uses the project database URL.

```powershell
.venv/Scripts/python.exe evaluation/multimodal_readiness.py --postgres-bin "C:/Program Files/PostgreSQL/17/bin" --regression
```

For the optional real English Tesseract tests, set `RUN_LOCAL_OCR_TESTS=1`, `TESSERACT_EXECUTABLE` and `TESSERACT_DATA_DIR` before running. Without these, local OCR opt-in tests are skipped. The isolated regression enables PostgreSQL tests against its temporary cluster and disables private Supabase Storage tests.

Run the console tests separately.

```powershell
test_ui/.venv/Scripts/python.exe -m unittest discover -s test_ui/tests -v
```

## Scenario and reliability

A synthetic tone is submitted to a scripted speech adapter returning a fixed code-mixed transcript. Scripted extraction supplies 1200 cm. A generated photograph fixture and injected OCR produce a conflicting 13 m. A real embedded-text PDF supplies 12 m. The worker confirms the PDF value, adds a typed 5 m width and confirms it. The existing rule computes 60 m². The scenario checks source links, unit normalization, required fields, next actions, conflicting observations, duplicate images, corrupt images, silent audio and original evidence access.

The first application process exits with a conflict outstanding. The second process reads the same PostgreSQL session and original test files, confirms the conflict, and completes the task. It checks replay, concurrent uploads, simultaneous observation revisions and retained history. A provider-wide simulated quota failure persists across the restart and is skipped until an explicit test-only reset. A file-backed storage adapter exists only in the test harness. Production private storage is unchanged.

Additional injected tests cover quota exhaustion, temporary rate limits, authentication failure, timeout and all providers unavailable. A speech failure preserves uploaded evidence and leaves the mandatory action pending. The console passes context through the API for image analysis and displays backend results without running intelligence locally.

## Measurement interpretation

Results are recorded in [the sample output](../evaluation/phase6_6_results.json). These are local, single-scenario measurements with scripted speech, extraction and image OCR. The PDF text parser, image quality checks, normalization, graph, planner, database and authorization code run normally. No model accuracy, Indian-language recognition quality, field performance or live costs can be inferred from the scripted outputs.

Latency is measured around in-process ASGI requests including local PostgreSQL work, authentication and client overhead. It excludes real network, microphone capture, external inference and deployment overhead. The sample is too small for a production latency claim. Validation is scored on the five explicitly checked session states, using exact missing-field sets and presence or absence of a contradiction.

The recorded run completed one task. Four of four scripted field outputs matched the fixture. Contradiction classification had 2 true positives, 3 true negatives, 0 false positives and 0 false negatives. Exact mandatory-field sets matched in 5 of 5 states. The workflow used 3 mock provider attempts, plus 1 separate quota-failure injection. Recovery made no repeat quota attempt.

| Stage | Requests | Median ms | p95 ms |
| --- | ---: | ---: | ---: |
| Before restart | 40 | 9.42 | 53.71 |
| After restart | 27 | 24.88 | 82.76 |

The isolated backend regression passed 141 tests and skipped 3 in 7.61 seconds. The standalone restart scenario ran separately, including the test that is opt-in during regression. Private Supabase Storage and the optional Future AGI SDK account for the other skips. All 11 Streamlit tests passed.

Initial fixture runs exposed two test assumptions about omitted null fields and the number of immutable confirmation revisions. Both assertions were corrected before the recorded run. Image analysis now accepts the same measurement context from the console as document and speech analysis.

## EY PS2 traceability

The supplied [EY problem statement](../PRAMAAN_Codex_Implementation_Pack/docs/reference/EY_Techathon_7.0_Problem_Statement_2.pdf) describes the challenge on pages 1–3 and judging criteria on page 4. The SRS identifiers below are team proposals.

| Requirement | Evidence and readiness |
| --- | --- |
| Guided prescribed checklist, FR-01/02 | Synthetic versioned template, prerequisites, next actions and restart verified. Official task pack and approved rules still required. |
| Speech and confirmation, FR-03/04 | Scripted code-mixed transcript and silent WAV rejection verified. Real Hindi, English, Odia, accents and noisy speech performance remain unverified. |
| Photos and documents, FR-05/06 | Corrupt image rejection, duplicate reuse, image provenance and PDF page references verified. Representative blur and multilingual OCR testing remain necessary. |
| Evidence attribution, units and conflicts, FR-07–09 | Source IDs and context checked; 1200 cm matches 12 m, while 13 m conflicts. Unresolved inputs block derived results. |
| Rules and correction, FR-10/11 | A supplied synthetic rectangle rule computes 60 m² after confirmation. Prior versions remain stored. |
| Adaptive actions and confidence, FR-12/13 | Mandatory and conflict actions are checked after submissions. Confidence assessments exist internally. A dedicated confidence display is not verified. |
| Dossier and expert escalation, FR-14/15 | Assigned expert read access and worker write restrictions verified. Dossier generation, formal expert rework and professional-request escalation remain unimplemented or unverified. |
| Stress demonstration | Synthetic silence, corrupt image, missing field and contradiction are exercised. Scripted code-mixing checks transport only. A genuine Indian-language or noisy-speech stress test is still required. |
| Security and recovery | Local role/assignment isolation, idempotency, concurrent revisions and process restart verified. Real Supabase sign-in and private storage were not exercised here. |

## Judging and Phase 7 assessment

| EY criterion | Current evidence and gap |
| --- | --- |
| Outcome quality, 25% | One synthetic task completes after human confirmation. Organizer task alignment and unseen tasks remain open. |
| Indian speech, 20% | Code-mixed text is scripted. Live recognition and accessibility evaluation remain open. |
| Reliability and safe failure, 15% | Failure injection, source retention and access checks pass. Formal escalation and rework need verification. |
| Technical execution, 15% | Existing modular services and PostgreSQL recovery verified. LangGraph orchestration is outside this phase. |
| Evidence and evaluation, 10% | Reproducible fixture and checks are available. Representative labelled data and baseline comparisons remain open. |
| Latency and cost, 10% | Local latency and mock attempts measured. Real network latency, provider usage and cost remain unknown. |
| Billion Voices reality test, 5% | No unseen organizer scenario evaluated. |

Phase 7 can use this fixture for integration rehearsal. Competition readiness remains conditional on the official task pack, a verified language/noise stress test, dossier and review workflow, live-provider approval and verification, and representative evaluation.

## Live-provider verification

No live provider calls, paid requests or hosted traces were made. AI mode remains mock, paid execution and live speech/vision/LLM and Future AGI remain disabled. Account eligibility, provider error formats, real model accuracy, latency and cost require separately approved testing. Private Supabase Storage and the optional Future AGI SDK are separate opt-ins.

## Limitations

The local fixture uses a test-only storage adapter and scripted speech/image extraction. It does not test real microphone, camera, browser permissions or production frontend behavior. Streamlit tests use mocked API responses. The isolated regression does not validate the deployed environment. Synthetic provider failures verify routing policy, not live provider behavior.
