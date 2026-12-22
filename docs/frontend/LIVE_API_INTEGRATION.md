# Live API integration

Live mode uses Supabase Auth and the existing FastAPI contract. See the [Phase 9.5 review](../PHASE9_5_REVIEW.md) for hosted verification and the migration blocker.

## Configuration

The ignored `frontend/.env.local` contains the confirmed project's public URL and publishable key, the local API URL and `VITE_DATA_MODE=mock`. Only the allowlisted public values enter a live build. Mock builds omit them. Never put service-role keys, database URLs, signing secrets or provider credentials in frontend configuration.

After approval of the hosted migration and renewed billing confirmation, use the backend's existing development configuration. Set its CORS origins to include the local frontend origin. Start the backend from the repository root with

```powershell
$env:CORS_ALLOWED_ORIGINS="http://127.0.0.1:5173"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In another PowerShell terminal, explicitly opt into live mode

```powershell
Set-Location frontend
$env:VITE_DATA_MODE="live"
npm run dev -- --port 5173 --strictPort
```

Remove the temporary environment overrides when finished. Keep AI mode mock and all live inference and hosted telemetry disabled.

## Behavior

Supabase restores and refreshes sessions. The backend resolves the role through `GET /me` and authorizes every resource. Queries are scoped by profile and cleared on sign-out or account changes. Mutations use idempotency keys and require explicit retries. A revision conflict refreshes the affected workspace. Failed live requests never substitute fixtures.

The worker can upload permitted files or typed evidence, record and confirm source-linked observations, inspect validation and graph state, escalate and submit. Supervisor actions use authorized user IDs supplied through an authorized channel. The session inspector accepts a known session ID because order listings do not contain one. Experts review specific dossier and session revisions and can reference historical or current evidence. Admin views are read-only.

Original evidence is downloaded through the authorized backend route. No public object URL or signed URL is generated. The API does not expose a general user directory, order activity feed, system-wide audit listing or configuration editing.

## Verification

Run the local production integration test without hosted services

```powershell
$env:PYTHONPATH="$PWD\backend"
.\.venv\Scripts\python.exe -m app.devtools.verify_local_live_ui --postgres-bin "C:\Program Files\PostgreSQL\17\bin" --production
```

The test starts an isolated loopback PostgreSQL cluster, applies existing migrations only to that disposable cluster, uses fake Auth responses and synthetic data, and stops the cluster afterward. Hosted verification tools require explicit project and free-allowance confirmation and stop at the documented billing-cycle boundary. Hosted workflow verification also checks for the dossier tables before writing.
