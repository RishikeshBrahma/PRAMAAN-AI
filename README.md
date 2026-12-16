# PRAMAAN AI

Backend-first implementation for EY Techathon 7.0, Problem Statement 2. The supplied organizer task pack is not available yet; any task fixtures must be explicitly marked synthetic. The API contract in `PRAMAAN_Codex_Implementation_Pack/contracts/openapi.yaml` governs backend routes. The Streamlit console is a temporary HTTP client; the production React frontend is maintained separately.

## Environment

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

Use `.env.example` as the configuration reference. Keep `AI_MODE=mock` and `ENABLE_PAID_LLM=false` for local work. PostgreSQL and Supabase credentials are blank in the template. Never commit `.env` or evidence files.

## Run the Phase 2 API

The local API uses a synthetic template and an in-memory repository. State resets when the process stops. If `.env` does not exist, initialize a local signing secret from `backend` with `python -m app.dev_tokens init`. If it already exists, set a random `MOCK_JWT_SECRET` of at least 32 characters.

With the virtual environment activated, run the following from the project root.

```powershell
Set-Location backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Swagger is available at `http://127.0.0.1:8000/docs`. Health and readiness are at `/api/v1/health` and `/api/v1/ready`.

In a second terminal with the environment activated, use the local token utility from `backend`. Capture tokens in variables for API requests. Do not share them.

```powershell
Set-Location backend
$supervisorToken = python -m app.dev_tokens supervisor
$workerToken = python -m app.dev_tokens worker
```

The synthetic worker ID is `00000000-0000-0000-0000-000000000003`. Use `Authorization: Bearer <token>` and an `Idempotency-Key` for each mutation. The [authentication design](docs/AUTHENTICATION.md) describes local identities and the proposed Supabase flow.

Run the suite from the project root with `python -m pytest -q`.

## Architecture boundaries

- FastAPI and the stable `/api/v1` OpenAPI contract are the client boundary.
- PostgreSQL is the durable source of truth; Supabase Auth/Storage are adapters around that backend.
- Deterministic normalization, validation, conflict handling and action ranking stay separate from AI candidate extraction and LangGraph orchestration.
- Provider outputs are candidates with provenance; they cannot override authorization, supplied rules or expert decisions.
- Evidence is private, immutable and source-linked; failed processing preserves the original evidence.
- Streamlit calls FastAPI over HTTP. React remains reserved for the frontend teammate.

See `docs/PHASE1_REVIEW.md` for Phase 1 architecture findings, contract checks and actual smoke-test results. The official task pack and service credentials remain external prerequisites for later integration phases.

See [development progress](docs/DEVELOPMENT_PROGRESS.md) for Phase 2 coverage and verification results.

