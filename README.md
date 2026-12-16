# PRAMAAN AI

Backend-first implementation for EY Techathon 7.0, Problem Statement 2. The supplied organizer task pack is not available yet; any task fixtures must be explicitly marked synthetic. The API contract in `PRAMAAN_Codex_Implementation_Pack/contracts/openapi.yaml` governs backend routes. The Streamlit console is a temporary HTTP client; the production React frontend is maintained separately.

## Phase 1 environment

Python 3.11 is required. Create the managed runtime and project environment with `uv`:

```powershell
uv python install 3.11
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt
```

AI/provider dependencies and Streamlit remain separate installs:

```powershell
uv pip install --python .venv\Scripts\python.exe -r backend\requirements-ai.txt
uv pip install --python .venv\Scripts\python.exe -r test_ui\requirements.txt
```

Copy `.env.example` to `.env` and supply only credentials for services you are authorized to use. Keep `AI_MODE=mock` and `ENABLE_PAID_LLM=false` for local work unless a live provider test is explicitly approved. PostgreSQL/Supabase credentials are intentionally blank in the template. Never commit `.env` or evidence files.

## Architecture boundaries

- FastAPI and the stable `/api/v1` OpenAPI contract are the client boundary.
- PostgreSQL is the durable source of truth; Supabase Auth/Storage are adapters around that backend.
- Deterministic normalization, validation, conflict handling and action ranking stay separate from AI candidate extraction and LangGraph orchestration.
- Provider outputs are candidates with provenance; they cannot override authorization, supplied rules or expert decisions.
- Evidence is private, immutable and source-linked; failed processing preserves the original evidence.
- Streamlit calls FastAPI over HTTP. React remains reserved for the frontend teammate.

See `docs/PHASE1_REVIEW.md` for Phase 1 architecture findings, contract checks and actual smoke-test results. The official task pack and service credentials remain external prerequisites for later integration phases.

