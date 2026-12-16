# Temporary Streamlit backend test console
Purpose: enable backend developer to test every API and AI workflow without waiting for React. Not final UX, not production portal. All operations via HTTP to FastAPI; no direct database access, provider calls or duplicated validation. Store access token/session IDs in Streamlit session_state; never display secrets. Test users use real auth or explicitly isolated local-only mock auth; mock mode must be rejected in production.
| Page/tab | Function |
|---|---|
| Connection | API base URL, health, login/token, mock/live indicator |
| Admin / template | List approved/simulated task templates, inspect rules |
| Supervisor | Create work order, assign worker, monitor status |
| Worker | Select assigned task, start/resume, display checklist and next action |
| Evidence lab | Record/upload audio, capture/upload photo, PDF/form upload, text observation; show processing status and errors |
| Evidence intelligence | Raw/normalized candidates, source locators, conflicts, confirmation, graph edges, derived values |
| Fallback diagnostics | Authorized provider attempt metadata, latency, schema failure, mock fault injection (local only) |
| Dossier/review | Generate/submit report, download PDF, expert review/rework |
Use Streamlit audio_input and camera_input if installed version supports them; file upload always available. Display TTS audio response if returned, otherwise text. Use HTTPX timeouts and polling only for explicitly pending processing. Prevent duplicate submissions via idempotency key stable across reruns. No fake success: show actual HTTP result. Separate role sessions or explicit logout. Diagnostics never leak provider credentials or other users' evidence.
Run from root after backend exists: terminal 1 `cd backend; python -m uvicorn app.main:app --reload`; terminal 2 `python -m streamlit run test_ui/app.py` (install test_ui requirements in selected venv). API_BASE_URL defaults to http://127.0.0.1:8000/api/v1. React later consumes identical OpenAPI schema, auth token, upload and report endpoints. Streamlit can be deleted without affecting backend tests or domain logic.
