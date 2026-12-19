# Phase 6.5 — Document intelligence

## Scope and architecture

PDFs enter through the existing evidence upload API and private storage. The service checks the content signature, declared MIME, size, PDF integrity, encryption, page count and dimensions. Original bytes are retained. Duplicate hashes are scoped to the session and reuse the first document's analysis reference.

PyMuPDF extracts text lines and page coordinates first. Pages with insufficient text or a substantial scanned region can use the existing local Tesseract adapter. Rendering is bounded by resolution and pixel count. OCR returns measured regions and confidence only when available. Rotated OCR pages omit coordinates. Page numbers are one-based and PDF regions use page points.

Only required template fields can be requested. Explicit labelled values are parsed locally. Conflicting local matches remain ambiguous. Optional semantic extraction sends bounded page text through the existing text router only when requested with approved model IDs and a call budget. Server capability, billing and health policy still apply. Values and units must be grounded in the referenced page text. Instructions in documents remain untrusted data. No document code is executed.

Candidates remain unconfirmed. Optional recording uses the existing normalization, evidence graph, contradiction, confidence, planning and workflow services. Comparisons require compatible context and units. Confirmation and correction remain human actions. The cache uses existing actor-scoped idempotency storage and includes document text and results, so restrict database access accordingly.

Supervisors can assign one expert reviewer to an order. The additive migration `0005_reviewer` adds the nullable reviewer foreign key. Assigned experts can retrieve the original PDF through the authorized, audited API. Other users retain existing session access rules. Downloads use no-store headers. No separate storage or database was introduced.

## Configuration

Keep `AI_MODE=mock`, `ENABLE_PAID_LLM=false`, `ENABLE_FUTURE_AGI=false` and existing live speech and vision restrictions. Local OCR is optional. Install Tesseract separately and configure `ENABLE_LOCAL_OCR`, `TESSERACT_EXECUTABLE`, `TESSERACT_DATA_DIR` and `TESSERACT_LANGUAGES`. Language data must already be installed. English synthetic OCR was verified locally. Hindi and Odia document accuracy remain unverified.

| Setting | Default | Purpose |
| --- | --- | --- |
| `PDF_MAX_PAGES` | 50 | Upload and extraction page limit |
| `PDF_RENDER_DPI` | 150 | Target OCR resolution |
| `PDF_MAX_RENDER_PIXELS` | 12000000 | Per-page render cap |
| `PDF_PROCESSING_SECONDS` | 45 | Cooperative processing budget checked between pages |

OCR subprocesses also have their own timeout. Native PDF operations cannot be interrupted by the cooperative deadline. Character and span limits can leave pages incomplete. Incomplete analyses are not cached or recorded automatically. Documents with complex layouts, handwriting, rotated content, or poor scans require review.

## API

All paths are under `/api/v1`.

- `POST /sessions/{session_id}/evidence` accepts a PDF with modality `document`.
- `GET /sessions/{session_id}/documents/{document_id}/status` reports validation and processing state.
- `POST /sessions/{session_id}/documents/{document_id}/analyze` accepts required `field_keys`, optional context and explicit recording. External processing additionally requires `allow_external`, approved provider/model pairs and `max_external_calls`.
- `GET /sessions/{session_id}/documents/{document_id}/original` retrieves the authorized original.
- `POST /work-orders/{order_id}/reviewer` assigns an expert profile and requires an idempotency key.

The temporary Streamlit console calls these endpoints. See [console instructions](../test_ui/README.md). The production frontend remains separate.

## Verification and benchmarks

Verification uses synthetic PDFs, injected provider failures and local OCR. PostgreSQL tests run in rollback-scoped transactions. The generated and agreed OpenAPI specifications validate. No live AI requests or hosted traces were made.

- Full backend suite with PostgreSQL and local English OCR enabled passed 134 tests, with 2 skipped in 343.91 seconds.
- The private Supabase Storage test was not opted in. The optional Future AGI SDK was absent from the core environment.
- All 10 Streamlit tests passed. The isolated HTTP smoke test passed 20 requests.
- Both OpenAPI specifications validated. Changed backend modules passed type checking with missing optional imports ignored.
- An initial full run had one timing-sensitive router test failure. The test-only deadline was widened from 30 ms to 300 ms to allow health-registry scheduling before the fake adapter starts. The final full run passed.
- The additive reviewer migration was applied to the configured PostgreSQL database. No destructive migration was run.

Local extraction benchmark, three runs per case, Windows/Python 3.11, synthetic single-line pages. Times include extraction and OCR subprocess startup, excluding fixture generation, upload, database and network. Other tests ran concurrently, so these are indicative measurements.

| PDF | Pages | Median ms | Maximum ms |
| --- | ---: | ---: | ---: |
| Embedded | 1 | 0.9 | 4.3 |
| Embedded | 5 | 2.3 | 2.8 |
| Embedded | 20 | 4.7 | 5.3 |
| Scanned | 1 | 163.7 | 166.6 |
| Scanned | 5 | 650.5 | 652.2 |
| Scanned | 20 | 4534.9 | 4908.4 |
| Hybrid | 1 | 158.4 | 177.7 |
| Hybrid | 5 | 917.6 | 1129.3 |
| Hybrid | 20 | 4997.7 | 11295.6 |

Reproduce with `python evaluation/benchmark_documents.py --ocr --tesseract <executable> --tessdata <directory> --runs 3`. Without `--ocr` only embedded cases run.

## Limitations and remaining work

- Local label parsing and external value grounding are conservative. Spelled-out numbers, unusual unit notation and complex tables can require manual entry.
- OCR quality and performance need representative authorized documents. Page classification uses text and image heuristics.
- Parsing runs in the API process. Native library calls have no hard process isolation. Deployments should apply resource and upload limits.
- Cached analyses contain document text. Retention and access controls must match the evidence store. The existing idempotency lookup may become expensive at high volume.
- Live provider accuracy, billing and hosted tracing remain unverified. No official organizer task rules were inferred.
