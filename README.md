# PRAMAAN AI

Backend-first implementation for EY Techathon 7.0, Problem Statement 2. The API contract in `PRAMAAN_Codex_Implementation_Pack/contracts/openapi.yaml` governs routes. The Streamlit console is a temporary HTTP client and the production React frontend is maintained separately.

## Environment

Use Python 3.11 and the project virtual environment. For a fresh checkout, create it with `uv venv --python 3.11 .venv` and install core dependencies with `uv pip install --python .venv\Scripts\python.exe -r backend\requirements.lock.txt`.

Use `.env.example` as the configuration reference. Keep `AI_MODE=mock` and `ENABLE_PAID_LLM=false`. For the PostgreSQL integration, configure `DATABASE_URL`, the Supabase project URL, publishable key, server only service role key, issuer, JWKS URL and private bucket. Set `PERSISTENCE_MODE=postgres` and `AUTH_MODE=supabase`. Keep `.env` local and never commit credentials or evidence.

## Database and authentication

Run `python -m alembic upgrade head` from the root with the environment activated after reviewing the migration for the target database. The initial additive migration has already been applied to the configured database. Downgrades are disabled. The `pramaan` schema uses row security and denies direct access to public client roles.

Create Supabase Auth users through the project’s Auth process, then provision each application profile with `python -m app.database.manage create-profile <auth-user-uuid> <role> --name <name>` from `backend`. Roles are `admin`, `supervisor`, `worker` and `expert`. The command only creates new profiles. The configured database has a clearly marked synthetic template for local testing. `python -m app.database.manage seed-synthetic` creates it in a local or test environment when absent.

React and Streamlit acquire user access tokens through Supabase Auth and send them as bearer tokens to FastAPI. The [authentication design](docs/AUTHENTICATION.md) explains verification and client flows.

## Run the API

With the virtual environment activated, run from the project root.

```powershell
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Swagger is available at `http://127.0.0.1:8000/docs`. Health and readiness are at `/api/v1/health` and `/api/v1/ready`. Readiness checks the database, private bucket and signing keys.

## Tests

Run `python -m pytest -q` from the root for local tests. Set `RUN_POSTGRES_TESTS=1` to opt into PostgreSQL integration tests. They use outer transactions and roll back synthetic records. Apply the latest Alembic migration first. Set `RUN_SUPABASE_STORAGE_TESTS=1` to verify the private bucket with the retained synthetic probe described in the Phase 3 review.

## Deterministic intelligence

The API accepts manually supplied observation candidates linked to evidence in the same session. Assigned workers can confirm or correct candidates. The graph, next action and session state are available through the versioned API. Confirmation records a worker assertion and never constitutes professional approval.

The in-memory repository includes a synthetic rectangle fixture. For local PostgreSQL testing, an operator may create it once with `python -m app.database.manage seed-synthetic-rectangle` from `backend`. This command only creates a new simulated, unapproved template. It refuses to overwrite an existing record.

Provider keys use `OPENAI_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` and `SARVAM_API_KEY`. The legacy `GOOGLE_API_KEY` is accepted when the Gemini key is empty. Keep keys in the local root `.env`. Defaults remain `AI_MODE=mock`, `ENABLE_LIVE_LLM=false` and `ENABLE_PAID_LLM=false`. Phase 6.1 adds opt-in text adapters. See the [Phase 6 review](docs/PHASE6_REVIEW.md) for configuration and limits.

Phase 6.2 adds an offline configuration check, gated live verification and optional metadata-only tracing. From the root, run `$env:PYTHONPATH='backend'; python -m app.devtools.verify_providers` to inspect configuration without contacting providers. Future AGI is disabled by default. See the [tracing setup](docs/FUTURE_AGI_INTEGRATION.md) and [Phase 6 review](docs/PHASE6_REVIEW.md) for safeguards and verification status.

Phase 4.1 adds a deterministic routing boundary and PostgreSQL provider health registry. See the [provider health guide](docs/PROVIDER_HEALTH.md) and [Phase 4.1 review](docs/PHASE4_1_REVIEW.md) for recovery policy, configuration and verification.

Phase 5 adds the [temporary Streamlit testing console](test_ui/README.md). It calls the existing API and displays offline mock provider diagnostics. See the [Phase 5 review](docs/PHASE5_REVIEW.md).

## Architecture

- FastAPI and the versioned OpenAPI contract are the client boundary.
- PostgreSQL stores profiles, task templates, orders, assignments, sessions, evidence metadata, idempotency records and audit events.
- Supabase Storage holds private original evidence. The API checks authorization before storage access.
- Deterministic domain logic remains separate from future AI extraction and orchestration.
- Streamlit calls FastAPI over HTTP. React remains reserved for the frontend teammate.

See [development progress](docs/DEVELOPMENT_PROGRESS.md), [Phase 3 verification](docs/PHASE3_REVIEW.md) and [Phase 4 review](docs/PHASE4_REVIEW.md). The organizer task pack remains unavailable. Local fixtures are explicitly synthetic.

Phase 6.3 adds optional Sarvam speech processing and a push-to-talk testing console. Speech remains disabled by default. See the [speech review](docs/PHASE6_3_REVIEW.md) for configuration, consent and pending live verification.

### Vision and OCR

Optional local Tesseract setup and gated vision configuration are described in [Phase 6.4](docs/PHASE6_4_REVIEW.md). The Python dependency lock is unchanged. Local OCR and live vision are disabled by default.

### Document evidence

The local-first PDF workflow supports page-linked extraction and authorized original review. See [Phase 6.5](docs/PHASE6_5_REVIEW.md) and the [testing console](test_ui/README.md).

### Multimodal readiness

The [Phase 6.6 review](docs/PHASE6_6_REVIEW.md) includes an isolated PostgreSQL restart test, synthetic measurements and EY PS2 readiness gaps.

### Evidence dossiers and review

Phase 8 adds versioned JSON, HTML and PDF dossiers with explicit expert review
and rework. See the [Phase 8 review](docs/PHASE8_REVIEW.md) and
[synthetic sample](output/pdf/synthetic_dossier.pdf).

Phase 6.8.2 adds an [offline Future AGI evaluation runner](docs/FUTURE_AGI_EVALUATION_STRATEGY.md), a synthetic CSV and a [measured static checklist comparison](docs/PHASE6_8_2_REVIEW.md). The baseline preserves one failed next-action case and excludes pending inference from the measured results.

## Local frontend and synthetic walkthrough

The browser-only `/demo` and `/login` preview uses synthetic fixtures and does not upload evidence. For local API-backed role flows, capture, mock speech/image suggestions, task validation, dossier review and the read-only task copilot, follow [docs/LOCAL_WORKSPACE.md](docs/LOCAL_WORKSPACE.md). That runner uses memory storage and blocks outbound network access; state resets when the API stops. No personal media or live providers.
