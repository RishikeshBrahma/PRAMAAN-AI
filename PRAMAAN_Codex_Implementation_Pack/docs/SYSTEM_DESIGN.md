# System design (HLD + LLD)
## Architecture decision
Modular monolith; stateless HTTP API with durable PostgreSQL sessions, private object storage, and separate test and production clients. No autonomous multi-agent swarm, separate graph DB, or mandatory vector database. Use approved structured task pack directly; optional RAG for longer instructions only.
```mermaid
flowchart TD
  S[Supervisor / admin] --> API[FastAPI /api/v1]
  W[Worker] --> API
  T[Streamlit test client] --> API
  R[Future React client] --> API
  API --> A[Auth and service layer]
  A --> DB[(PostgreSQL)]
  A --> B[(Private evidence storage)]
  A --> G[LangGraph workflow]
  G --> X[STT / OCR / PDF / vision adapters]
  X --> L[Capability-aware LLM router]
  L --> P[Groq / Gemini / OpenAI]
  X --> N[Normalize observations]
  L --> N
  N --> E[Dynamic Evidence Graph]
  E --> V[Rules and conflicts]
  V --> Q{Permitted action?}
  Q -->|Collect / clarify| NB[Next Best Evidence Engine]
  NB --> W
  Q -->|Ready or escalate| D[Dossier]
  D --> H[Qualified expert review]
  G --> DB
```
## Technology stack
| Layer | Choice |
|---|---|
| Runtime | Python 3.11; validate compatibility, lock after smoke tests |
| API | FastAPI, Uvicorn, Pydantic, HTTPX |
| DB | PostgreSQL, SQLAlchemy, Alembic, psycopg |
| Auth/storage | Supabase Auth JWT verification, private Supabase Storage; local test adapter |
| LLM | LangChain core and provider packages for Groq, Google GenAI, OpenAI |
| Orchestration | LangGraph, PostgreSQL checkpoint adapter |
| Speech | Sarvam STT/TTS; text/manual correction if unavailable |
| Image/PDF | OpenCV headless, PaddleOCR (optional separate install), PyMuPDF |
| Domain | NetworkX, Pint, custom Python rules and planner |
| Report | ReportLab, JSON |
| Test UI | Streamlit + HTTPX |
| Future UI | React, TypeScript, Tailwind, frontend teammate |
| Tests | pytest, pytest-asyncio, mock adapters, PostgreSQL integration tests |
## LLD and folder architecture
```text
PRAMAAN-AI/
  AGENTS.md
  docs/                         # this specification pack
  contracts/openapi.yaml
  backend/
    app/
      main.py                   # application factory, routes, lifespan
      core/                     # config.py, security.py, errors.py, logging.py
      api/v1/                   # health, users, templates, work_orders, sessions,
                                # evidence, copilot, reports, reviews
      schemas/                  # Pydantic requests, responses, provider schemas
      models/                   # SQLAlchemy entities
      repositories/             # transaction-scoped persistence interfaces
      database/                 # engine, session, migrations integration
      services/                 # task, assignment, evidence, report, review
      intelligence/             # evidence_graph, normalization, rule_engine,
                                # contradiction, confidence, evidence_planner
      ai/
        providers/              # base, groq, gemini, openai, sarvam, router
        speech/                 # transcribe, synthesize
        vision/                 # quality, OCR, visual extraction
        documents/              # PDF extraction and source location
        prompts/                # versioned templates, schema instructions
      orchestration/            # state, graph, nodes, routing, checkpoints
      task_packs/               # approved configs; separate simulated fixtures
    migrations/
    tests/                      # unit, API, integration, regression
    requirements.txt
    requirements-ai.txt
    .env.example
  test_ui/                      # Streamlit API-only client
    app.py
    api_client.py
    requirements.txt
  frontend/                     # reserved for React teammate
  evaluation/                   # authorized/synthetic fixtures and benchmarks
  .gitignore
  README.md
```
## Component interfaces
TaskService.create_order(template_version, site, supervisor), assign(order, worker), start(order, actor), resume(session, actor). EvidenceService.ingest(session, file, idempotency_key), process(evidence_id), confirm(session, observation_id, revision, actor). ProviderRouter.extract(request, schema), returns candidate fields + provider metadata, never writes DB. Normalizer.normalize(candidate), EvidenceGraph.add_revision(), RuleEngine.evaluate(snapshot, rules), ConflictDetector.compare(), EvidencePlanner.select(), ReportService.generate(snapshot), ReviewService.record_decision(). All services enforce authorization at API/service boundary. Repositories own persistence, not business decisions. Use transaction-scoped writes with optimistic revision checks and idempotency keys; external inference outside DB transactions; recheck revision before applying results. Process evidence via bounded request for MVP or durable job with polling if slow; do not rely on volatile background jobs for guaranteed completion. REST contract returns explicit processing/failed states.

## Phase 6.4 implementation notes

Image quality uses the existing OpenCV service. An optional local Tesseract CLI supplies source regions and text lines. The existing provider router handles explicitly approved vision model scopes and call budgets. Original evidence remains in private storage, while unconfirmed observations and provenance use the existing intelligence persistence.

The image analysis cache uses the existing actor-scoped idempotency store. As with speech transcription, bounded inference runs while the idempotency transaction is held to serialize identical requests. This is an exception to the general preference above for inference outside database transactions. A future design can revisit connection occupancy if concurrent workloads require it.

## Phase 6.5 document evidence

PDFs use the existing private evidence store. The document service verifies hashes, extracts embedded text or bounded local OCR, and records page-linked candidates through the deterministic intelligence service. External semantic extraction is separately authorized through the existing router. An explicitly assigned expert can retrieve the original PDF. See [Phase 6.5](../../docs/PHASE6_5_REVIEW.md).
