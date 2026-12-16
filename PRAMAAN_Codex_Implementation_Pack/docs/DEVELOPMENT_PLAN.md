# Phased implementation and checkpoints
Use Windows PowerShell, Python 3.11. From repo root: `py -0p`, `git --version`, `py -3.11 -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, `python -m pip install --upgrade pip`. If activation blocked, use `.venv\Scripts\python.exe` directly. No global installs. Initialize git only if absent. Create .gitignore for .env, venv, caches, local evidence, DB dumps; commit .env.example only.
| Phase | Deliverable | Exit test |
|---|---|---|
| 1 | Review docs, API contracts, scaffold folders; environment + requirements | Python import smoke, no secrets, OpenAPI parses |
| 2 | FastAPI app factory, health, error envelope, Pydantic DTOs, mock repository and endpoints | pytest + Swagger; assign/start simulated task |
| 3 | PostgreSQL migrations, Supabase auth/storage adapters, repositories | migration on disposable DB, RBAC, persistence/restart, idempotency |
| 4 | Pure graph, normalization, rules, conflict detection, planner | deterministic fixture tests, correction propagation |
| 5 | Streamlit basic API test console | assignment/start/evidence mock flow via HTTP |
| 6 | Groq/Gemini/OpenAI adapters/router; Sarvam, local vision/OCR/PDF | mocked failover tests, explicit opt-in live smoke |
| 7 | LangGraph workflow and checkpoint persistence | resume, targeted clarification, no loop, failure recovery |
| 8 | Dossier, expert review, complete Streamlit console | end-to-end report with evidence and unresolved issues |
| 9 | React contract handoff, regression, deployment docs, benchmark | actual measured metrics, security and contract tests |

Core requirements: fastapi, uvicorn[standard], pydantic, pydantic-settings, python-dotenv, python-multipart, httpx, sqlalchemy, alembic, psycopg[binary], supabase, pyjwt[crypto], pytest, pytest-asyncio. AI requirements: langchain, langgraph, langchain-groq, langchain-google-genai, langchain-openai, langgraph-checkpoint-postgres, networkx, pint, opencv-python-headless, pymupdf, reportlab. Add native SDK packages only if adapter needs them; PaddleOCR and compatible runtime separately. Test UI: streamlit,httpx. Resolve actual compatible versions and pin after installation; do not claim this list is a tested lockfile. Core graph libraries may be installed in Phase 4 before full AI dependencies.
Configuration: APP_ENV, DATABASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SERVICE_ROLE_KEY (server only), JWT issuer/audience/JWKS settings, STORAGE_BUCKET, API_BASE_URL, CORS_ALLOWED_ORIGINS, upload limits, AI_MODE and provider settings in LLM_FALLBACK.md. Use local mock for early phases; actual credentials supplied by developer. No production bypass. Keep CORS restricted to configured React origins; Streamlit calls server-to-server.
Benchmark: compare fixed checklist, prompt-only LLM and full system on same held-out task fixtures. Measure field accuracy, source attribution, conflict precision/recall, missing evidence recall, action count/time, p95 latency, cost, safe escalation. Include noisy/code-mixed speech plus blurred/conflicting evidence; report failed cases. Proposed targets in SRS, not measured results. Official task pack remains blocker for final domain acceptance, not for simulated implementation.
