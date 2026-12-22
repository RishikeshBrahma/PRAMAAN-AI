# Live API integration

Live mode uses Supabase Auth and the existing FastAPI contract. The [Phase 9.5 review](../PHASE9_5_REVIEW.md) records hosted verification at 0006_reports.

## Configuration

The ignored frontend/.env.local holds public Supabase configuration, the local API URL and VITE_DATA_MODE=mock. Only allowlisted public values enter a live build. Mock builds omit them. Keep service-role keys, database URLs, signing secrets and provider credentials on the server.

For an authorized development session, confirm the project, current billing allowances and restrictions before contacting hosted services. Keep AI_MODE=mock, paid and live inference disabled, and hosted telemetry disabled. Set CORS to the local frontend origin. From the repository root

~~~powershell
$env:CORS_ALLOWED_ORIGINS="http://127.0.0.1:5173"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
~~~

In a second PowerShell terminal, explicitly opt into live mode

~~~powershell
Set-Location frontend
$env:VITE_DATA_MODE="live"
npm run dev -- --port 5173 --strictPort
~~~

Remove temporary environment overrides afterward.

## Behavior

Supabase restores and refreshes sessions. The backend resolves roles through GET /me and authorizes each resource. Queries are scoped by profile and cleared on sign-out or account changes. Mutations use idempotency keys and explicit retries. Revision conflicts refresh the affected workspace. Live failures never substitute fixtures.

Workers can upload permitted files or typed evidence, confirm source-linked observations, inspect validation and graph state, escalate and submit. Supervisor assignments require authorized user IDs supplied through an authorized channel. Session inspection accepts a known session ID. Experts review specific dossier and session revisions. Admin views are read-only.

Original evidence is downloaded through the authorized backend route. The application generates no public object URL or signed URL. The API has no general user directory, order activity feed, system-wide audit listing or configuration editing.

## Verification

The local production integration test uses a disposable loopback PostgreSQL cluster, fake Auth responses and synthetic data

~~~powershell
$env:PYTHONPATH="$PWD\backend"
.\.venv\Scripts\python.exe -m app.devtools.verify_local_live_ui --postgres-bin "C:\Program Files\PostgreSQL\17\bin" --production
~~~

Hosted verification requires renewed project and free-allowance confirmation for the current billing cycle. The hosted scripts use existing development identities, synthetic records in a rollback-only transaction and temporary private objects. They do not establish independent hosted transaction concurrency or a full hosted process restart. Local PostgreSQL tests cover those cases. No hosted screenshots are retained.
