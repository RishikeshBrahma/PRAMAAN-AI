# Phase 1 review and smoke-test record

Date: 2026-12-16
Scope: repository/environment inspection, architecture review, initial scaffold/configuration, dependency resolution, and OpenAPI validation only. No API endpoints, persistence logic, AI workflows, or Streamlit screens have been implemented.

## Environment and repository findings

- The implementation pack was the only workspace content. It had no backend, frontend code, virtual environment, or Git repository; no teammate application code was present to preserve.
- Host `py -0p` listed Python 3.14 runtimes only; `git --version` returned `2.54.0.windows.1`.
- Installed managed CPython 3.11.15 with `uv python install 3.11`. The environment was recreated at the workspace root from the core lock file after relocating the scaffold. Core backend dependencies are installed in that environment. `backend/requirements.lock.txt` records the resolved core environment; AI dependencies are kept separate and have only been dry-run resolved.
- Initialized Git because no repository existed, then moved `.git` to the workspace root with the scaffold. `.gitignore` excludes secrets, virtual environments, local evidence/data, generated reports and database dumps. Reference PDF/DOCX files are not ignored.

## Design and contract findings

1. **Current routes:** the SRS v1.0 examples use `/tasks/sessions`, `/confirmations`, `/reports`, and plural `/reviews`. The v1.1 amendment declares `contracts/openapi.yaml` authoritative. It instead uses work orders, `/sessions`, `/submit`, and singular `/review`. Implement against the OpenAPI contract unless the frontend agreement approves a contract change.
2. **Authentication entry point:** the contract globally requires bearer JWTs (except health) but has no login/token endpoint. The Streamlit spec mentions login/token. The intended token acquisition flow must be settled before the Phase 2 authenticated API and UI integration; the server must not expose or send its Supabase service-role key to a client.
3. **Provisional payloads:** OpenAPI describes nested objects as provisional. Template/rule/action and graph payload shapes need frontend agreement before implementation relies on undocumented fields.
4. **Error response declarations:** most operations declare the same broad set of 4xx/429/503 responses, including health. This is syntactically valid but may overstate route-specific behavior. Preserve the contract for the initial implementation and refine with frontend agreement.
5. **List scalability:** work-order/template endpoints return unpaginated arrays. Pagination/filter behavior is unspecified; this is acceptable for the proposed MVP but should be agreed before production scale.
6. **Graph semantics:** keep conflict links separate from dependency edges; only dependency edges require acyclicity. This follows `FUNCTIONAL_LOGIC.md` and avoids treating contradictions as computation dependencies.
7. **Task boundaries:** the supplied EY statement requires one organizer-defined task and prohibits professional decisions. The organizer task pack is not present. Rooftop examples remain simulated only; no approved task fixture or rules are available yet.
8. **Database/provider runtime:** no PostgreSQL/Supabase instance or API credentials were supplied. No database, authentication, storage, or live provider integration has been claimed or attempted.

## Actual checks run

- `uv python install 3.11` — installed CPython 3.11.15.
- `uv venv --python 3.11 .venv` — created the project virtual environment.
- `uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt` — installed 55 resolved core packages (before adding pip for the smoke tooling).
- `uv pip check --python .venv\Scripts\python.exe` — passed; 56 packages compatible after pip was added.
- `.\.venv\Scripts\python.exe -m pip check` — passed; no broken requirements.
- `.\.venv\Scripts\python.exe -c "import sys, yaml, fastapi, pydantic, sqlalchemy, alembic, psycopg, supabase, jwt, httpx; print('python', sys.version.split()[0]); print('imports=PASS')"` — passed on Python 3.11.15.
- `uv pip install --dry-run --python .venv\Scripts\python.exe -r backend\requirements-ai.txt` — dependency resolution passed (80 packages resolved; install intentionally deferred).
- `uvx --from openapi-spec-validator openapi-spec-validator PRAMAAN_Codex_Implementation_Pack/contracts/openapi.yaml` — passed (`OK`). A separate Python YAML parse confirmed OpenAPI 3.1.0, 20 paths and 18 schemas.
- `pytest` — not run: no application tests exist in Phase 1 and no test files were added. Database/auth/provider smoke tests are blocked on a disposable DB and authorized credentials.

## Phase boundary and next work

Phase 1 scaffold and dependency/configuration files are in place. Next is Phase 2: application factory, health endpoint, error envelope, typed DTOs and mock repository/endpoints, implementing the existing OpenAPI surface without success-shaped placeholders. Resolve the API token acquisition choice with the frontend owner before auth/UI integration. The organizer task pack remains a later domain-acceptance blocker.

