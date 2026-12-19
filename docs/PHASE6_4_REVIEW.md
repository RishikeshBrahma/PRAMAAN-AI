# Phase 6.4 — Vision and OCR

## Scope

Image quality, local OCR, optional vision extraction and source-linked review now use the existing evidence, provider and intelligence services. All fixtures are synthetic. No organizer requirements or professional decisions are inferred.

## Processing

Uploads retain the original private object. The existing OpenCV assessment checks headers, decoded dimensions, size, sharpness, brightness and contrast. Poor images remain stored and require recapture before automated extraction. Duplicate hashes are identified within the same session. The thresholds are heuristics and may reject valid images.

The analysis endpoint checks session ownership and verifies the stored hash. It uses local OCR first. The initial adapter runs the optional Tesseract CLI with explicitly installed language files, a process timeout and no downloads. It returns text lines, measured pixel regions and mean word confidence when available. The deterministic parser accepts explicitly labelled values and visible supported units. Missing, ambiguous and incompatible values require manual review.

The optional vision path uses the existing router, health registry, billing policy and deadline. The request must name approved provider/model pairs and a maximum call count. No external request is made when local OCR supplies all requested fields. The image sent is the original evidence, subject to a 10 MB external limit. Source IDs and field keys are validated. Vision outputs have no asserted bounding box or confidence.

Candidates can be returned for review or explicitly recorded as unconfirmed observations. Recording uses existing normalization, graph, contradiction, confidence, planning and workflow persistence. Context must match existing observations for comparisons. Human confirmation remains a separate action. Existing observations are retained.

Successful analysis is cached through the existing actor-scoped idempotency store, keyed by session, original evidence hash, options and pipeline configuration. Duplicate images reuse the original evidence reference. This store contains OCR text and candidates and requires the same database access controls as evidence metadata. Analysis holds an idempotency transaction during bounded processing. Empty or failed analyses are not cached. A partial successful result can be cached, so change the requested fields or options to retry missing fields.

## Configuration

Keep `AI_MODE=mock`, `ENABLE_PAID_LLM=false`, `ENABLE_FUTURE_AGI=false`, `ENABLE_LIVE_SPEECH=false` and `ENABLE_LIVE_VISION=false` by default. Set `ENABLE_LOCAL_OCR=true` only after installing Tesseract and setting `TESSERACT_EXECUTABLE`, `TESSERACT_DATA_DIR` and `TESSERACT_LANGUAGES`. Supported settings are `eng`, `hin`, `ori`, `eng+hin`, `eng+ori` and `eng+hin+ori`. Each selected traineddata file must be present. No Python OCR package was added.

PaddleOCR 3.8.0 and PaddlePaddle 3.3.1 have compatible Windows/Python 3.11 wheels and resolved in a dry run. The resolver would replace NumPy and add OpenCV contrib alongside the existing OpenCV package. The optional CLI avoids changing the core lockfile or introducing overlapping OpenCV distributions.

Live vision requires explicit server enablement, configured SecretStr credentials, a supported model, billing classification and the existing free-tier allowlist. The default billing classification is unknown and blocks calls. The client must separately approve the exact model and request budget for each image analysis. Free classification is an operator attestation and cannot guarantee a provider will not charge. Obtain approval before enabling any live request. Paid calls remain disabled by default.

## Documented capabilities

- Gemini primary proposal `gemini-3.5-flash-lite` supports image input and structured JSON. See [model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), [image input](https://ai.google.dev/gemini-api/docs/image-understanding) and [structured output](https://ai.google.dev/gemini-api/docs/structured-output).
- OpenAI `gpt-4o-mini` supports image inputs and structured outputs. See [vision](https://platform.openai.com/docs/guides/images-vision) and [structured outputs](https://platform.openai.com/docs/guides/structured-outputs).
- Groq `qwen/qwen3.8-27b` is listed for vision and strict structured outputs. See [vision](https://console.groq.com/docs/vision) and [structured outputs](https://console.groq.com/docs/structured-outputs). Joint support for this exact request shape remains unverified live.
- [Tesseract CLI documentation](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html) describes TSV and language selection. [PaddleOCR installation](https://www.paddleocr.ai/main/en/version3.x/installation.html) informed the dependency evaluation.

Unsupported model IDs are never registered. Model availability, account eligibility, actual billing, accuracy and live provider behavior remain unverified. OCR language accuracy requires separate evaluation on representative authorized samples.

## API and console

`GET /api/v1/sessions/{session_id}/images/{image_id}/quality` returns the recorded quality signals.

`POST /api/v1/sessions/{session_id}/images/{image_id}/analyze` accepts `field_keys`, optional `context`, `record_candidates`, `allow_external`, `approved_models` with provider/model pairs and `max_external_calls` from 1 to 3. External processing is off by default. Responses include source IDs, OCR lines, candidates, recommendations and available usage/latency. Existing confirmation endpoints resolve recorded candidates.

The temporary Streamlit console supports upload, camera capture, preview, quality inspection and analysis. It remains an HTTP client. Provider diagnostics remain in the administrator panel. Camera capture requires browser permission and a secure context or localhost.

## Observability and limitations

Existing optional tracing receives fixed metadata and numerical timings only. Images, OCR text, prompts and credentials are excluded. Future AGI remains disabled. No live vision calls or hosted traces were sent.

Local OCR is limited to labelled lines and exact supported units. Layout, handwriting, rotated text, non-Latin accuracy and image quality thresholds need representative validation. The installed local Tesseract verification used English synthetic text only. No migration was needed because provenance and cached results use existing JSONB persistence. Native OCR installation is optional and is not included in the Python lockfile.

## Verification

- PostgreSQL-enabled backend regression with local OCR enabled for its opt-in test passed 121 tests and skipped 2 in 244.40 seconds. The private Supabase Storage test required separate opt-in. The optional Future AGI SDK was absent from the core environment.
- The new PostgreSQL test verified persisted provenance, workflow revision and cached replay using a rollback-scoped transaction.
- A local Tesseract 5.4.0 synthetic English image test extracted `length: 13 m` with a measured region and confidence. Hindi and Odia recognition were not tested.
- All 9 Streamlit tests passed. Camera hardware and browser permissions remain unverified.
- The agreed and generated OpenAPI specifications passed validation. Type checks passed for the changed backend modules.
- Mock HTTP transports and injected adapters covered source validation, fallback, billing restrictions, request budgets and unauthorized access. No live AI requests or hosted traces were made.
