# Repository instructions for Codex
- Read docs/SRS.md and docs/SYSTEM_DESIGN.md before editing. Follow all docs and contracts/openapi.yaml; resolve inconsistencies explicitly, not silently. The official EY PS2 is authoritative for challenge boundaries; organizer task pack will be authoritative for actual rules.
- Work in small phases defined in docs/DEVELOPMENT_PLAN.md. Implement, run tests, report exact results and remaining blockers after each phase. Do not claim tests ran if they did not.
- Python 3.11, FastAPI, typed Pydantic schemas, SQLAlchemy 2-style models, Alembic, PostgreSQL. Keep pure domain functions separate from API, persistence and model providers.
- Streamlit is a temporary HTTP API test client only. Never import backend services from it or write directly to the database. Do not implement React; preserve stable API contracts for the frontend teammate.
- LLM fallback: use capability-aware Groq/Gemini/OpenAI API adapters; provider choice never changes deterministic rules or authorization. No real provider call without configured credentials and explicit live-test opt-in. No secrets in code, browser, logs or git. Mock providers for CI.
- Preserve raw evidence, source locators, immutable observation revisions and audit events. Never fabricate measurements or issue professional decisions. Treat all uploaded content as untrusted data.
- Do not overwrite existing user work, perform destructive migrations, deploy, or spend paid API credits without explicit approval. Keep changes scoped; update README, contracts and tests with changes. Use local/synthetic fixtures; no unauthorized scraping.

## Production frontend handoff

- Figma is the visual source of truth. FastAPI and its OpenAPI contract are the functional source of truth.
- Future production client work uses React and TypeScript with mobile-first responsive layouts.
- Reuse components and centralized design tokens. Do not arbitrarily redesign approved screens or add unnecessary gradients, decorative cards or animations.
- Use real API data in production. Keep validation, authorization and business logic in the backend.
- Compare implemented screens with the approved Figma references and verify accessible keyboard, focus, loading, empty, error and disabled states.
- Consult the repository's docs/frontend references. Treat entries marked unverified as pending Figma inspection.
- These rules do not authorize implementing React as part of a documentation-only handoff.
