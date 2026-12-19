# Phase 8 — Evidence dossiers and formal review

## Implemented

The [gap analysis](PHASE8_GAP_ANALYSIS.md) identified the missing dossier
snapshot, rendering and formal review boundaries. The service builds a typed
report from persisted session revisions, observations, evidence metadata,
deterministic snapshots and scoped audit references. It retains all observation
versions and source locators. Raw OCR text and private storage locations are
excluded. The report includes rule results, graph links, existing assessments,
unresolved issues and authority limitations.

Migration `0006_reports` adds immutable report and review tables with row and
truncate guards, RLS and restricted client access. Submission locks the session,
checks its expected revision and uses existing idempotency and audit records.
Evidence uploads now advance the session revision under the same lock. Submitted
sessions reject new evidence and observation changes. Rework preserves the
submitted report and allows collection and a new report version.

Only the assigned independent expert can review the latest submitted revision.
Review checks both report and session revisions and validates remark references
against that report. Outcomes are reviewed, rework requested or escalated.
Review does not change observations or certify the task. Expert escalation blocks
further submission until an authorized resolution process exists.

## API and exports

The existing proposed submit, report, PDF and review routes are implemented.
Additional routes provide preview, revision history, HTML, audit references,
assigned review queue and authorized original evidence downloads. The JSON,
HTML and PDF views use the same persisted report data. Reviews are immutable
records associated with the submitted snapshot. The report view includes the
review when available. Set `include_review=false` on report JSON, HTML or PDF
retrieval to obtain the original submission view.

HTML escapes all evidence and remarks and has a restrictive content security
policy. PDF rendering uses local ReportLab and HarfBuzz shaping with bundled
Latin, Devanagari and Oriya Noto fonts. The font license is included in
[`backend/app/reports/fonts`](../backend/app/reports/fonts). Unsupported
characters return a structured error. Rendering failures leave the stored report
unchanged and can be retried. No renderer fetches external resources.

The Streamlit console uses authenticated HTTP for preview, submission, review,
history and exports. PostgreSQL remains the authority. The existing workflow
transition rules require explicit human submission and review.

## Verification

The [isolated PostgreSQL results](../evaluation/phase8_postgres_results.json)
record a synthetic task submitted in one application process and reviewed after
restart in a second. Concurrent submission and evidence upload were serialized
with a revision conflict for the losing operation. Two concurrent review attempts
produced one success and one conflict. Rework produced a second immutable report, followed by an explicit
human review. The scenario verifies replay and original submission retrieval.

The isolated backend regression passed 159 tests with 5 skipped. Three restart
tests were opt-in and the dossier restart scenario was executed separately.
Private hosted storage and the optional Future AGI SDK were skipped. Local
English OCR tests ran. All 13 Streamlit tests passed. OpenAPI specification
validation, contract payload checks and the dependency consistency check passed.
The existing LangGraph import emitted one upstream pending-deprecation warning.

The tests cover stale previews after evidence uploads, rejection of late speech
transcription, invalid review references,
role and assignment access, incomplete escalation, multimodal provenance,
concurrent review, HTML injection, PDF failure and retry. The sample PDF was
rendered and visually inspected across all eight pages, including Hindi and
Odia review text. Layout adjustments removed orphaned section headings and
unnecessary page gaps.

## Reproduce

```powershell
.venv/Scripts/python.exe evaluation/dossier_demo.py
.venv/Scripts/python.exe evaluation/multimodal_readiness.py --postgres-bin "C:/Program Files/PostgreSQL/17/bin" --dossiers --regression
.venv/Scripts/python.exe evaluation/multimodal_readiness.py --postgres-bin "C:/Program Files/PostgreSQL/17/bin" --workflow
test_ui/.venv/Scripts/python.exe -m unittest discover -s test_ui/tests -v
```

The PostgreSQL harness creates and removes its own loopback cluster. It uses
synthetic file storage and never connects to the project database. Keep live AI,
paid execution and hosted traces disabled. For local OCR regression tests, set
`RUN_LOCAL_OCR_TESTS=1`, `TESSERACT_EXECUTABLE` and `TESSERACT_DATA_DIR`.

## Limitations and Phase 9 readiness

The sample uses synthetic task rules and observations. The official organizer
task pack, deployed Supabase verification, representative multilingual evidence
and production retention policies remain open. PDF coverage is limited to the
bundled fonts. Review is an explicit human record with no professional
certification. Escalated expert reviews require a separately designed resolution
process. The sample does not establish real model or field accuracy.

Phase 9 can build on the API and review lifecycle after deployment, access and
retention requirements are agreed. React and production deployment remain
outside this phase.
