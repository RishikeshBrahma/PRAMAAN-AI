# Phase 4 review

## Scope and outcome

Phase 4 implements deterministic functional intelligence for synthetic tasks. Provider integration, AI orchestration, React and Streamlit changes remain outside this phase. The official organizer task pack is unavailable. No fixture represents an organizer requirement or a professional decision.

## Implemented

- Typed observation, source, context, confirmation, graph, rule and assessment schemas.
- Evidence quality checks for size, UTF-8, PDF headers and bounded image decoding with OpenCV and NumPy. Image sharpness is a local heuristic. Audio quality and PDF content quality remain unknown.
- Pint normalization for an explicit set of supported units. Original values and units remain available. Comparisons require matching measurement context when configured.
- NetworkX dependency graphs with cycle rejection, separate conflict and supersession links, descendant traversal and derived rule nodes.
- Registered required, source, range, tolerance and rectangle-area rules. Unconfirmed or conflicting inputs block derivation. Rule results use pass, fail or unknown.
- Contradiction detection, categorical confidence signals, permitted-action ranking and workflow transitions. Human confirmation records an assertion. Review readiness does not approve or submit a professional decision.
- PostgreSQL observation revisions and snapshots, row locking, idempotent writes and audit events. Migrations `0002_intelligence` and `0003_history_guard` add history tables, RLS and immutable history guards.
- Contract routes for observations, evidence graphs, next actions and confirmations. A documented additive POST on the observations route accepts manually supplied candidates. The assigned worker must link evidence belonging to the same session.

## Architecture decisions

Pure engines live in `backend/app/intelligence`. The service layer checks ownership, validates source references and coordinates atomic persistence. PostgreSQL stores immutable revision payloads with indexed session and field identities. Each change records a new snapshot and updates the session under a row lock. Existing evidence without quality metadata remains unknown.

A confirmation or correction creates a new revision and resolves earlier alternatives for that field. A later conflicting candidate reopens the issue. Correction reasons are retained when supplied, and corrections require a reason. A worker can submit a new candidate if the original unit or context needs correction.

The planner filters configured actions by role, prerequisites, issue codes and retry budget before ranking. Field prerequisites are checked for cycles and enforced at collection. The initial and subsequent snapshots retain bounded ranking inputs, eligibility reasons and the selected action ID. Scores are heuristics. Confidence uses confirmation, linked sources, agreement and measured quality where available. Neither score is a calibrated probability. Missing permitted actions cause escalation.

The synthetic rectangle fixture demonstrates 20 by 15 meters, a conflicting length of 18 meters and recomputation to 270 square meters after confirmation. The fixture is simulated and unapproved. It is available in memory and can be created in a local database with the create-only command documented in the README.

## Verification

- Python 3.11 local suite produced 30 passed and 3 skipped. The skipped tests require explicit PostgreSQL or Supabase Storage opt-in.
- With PostgreSQL tests enabled, the suite produced 32 passed and 1 skipped in 110.21 seconds. Both PostgreSQL tests used synthetic records in rollback-only outer transactions. The skipped test requires a live Supabase Storage probe.
- The PostgreSQL migrations were each tested within a transaction and then applied additively. The configured database reached `0003_history_guard`. Client roles were checked for SELECT access on the new tables and had none.
- Read-only metadata comparison found zero differences. Row security and truncate guards were verified on both history tables.
- Tests cover the component engines, unit conversion, conflicting and corrected observations, authorization, stale revisions, idempotency, source ownership, contract shapes and payloads, persistence and immutable observation updates.
- `uv pip check` reported compatible installed packages. The Python 3.11 core lock was resolved offline with NetworkX, Pint, NumPy and OpenCV. The lock excludes optional AI packages. Existing environment packages were left installed.
- No live AI provider calls were made. The live Supabase Storage probe was intentionally not repeated. Phase 3 verification remains documented separately.

## Configuration and security

The four provider keys use Pydantic SecretStr. Gemini also accepts the legacy `GOOGLE_API_KEY` name. The root environment file was left unchanged. `AI_MODE=mock` and `ENABLE_PAID_LLM=false` remain enforced.

Credential-like values were found in the environment template and removed. They appeared in tool output during the initial review. If those values were real, revoke and rotate them with their providers and review repository history and any prior exposure. No values are recorded here.

## Limitations and remaining blockers

- Official task rules, approved tolerances and domain acceptance require the organizer task pack.
- Extraction, OCR, speech transcription, model routing, fallback and LangGraph orchestration remain deferred to their planned phases. Manual candidate entry is required.
- PDF content quality and audio quality are unmeasured. Image sharpness thresholds and confidence categories require validation against labelled data.
- The workflow supports readiness and escalation. Submission and qualified review interfaces remain future work.
- Live Supabase Storage was not reverified in this phase. No production load or concurrent-client stress benchmark was performed.
