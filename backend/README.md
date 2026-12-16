# Backend

The Phase 2 API runs with a process-local task repository and local JWTs. Run `python -m uvicorn app.main:app --host 127.0.0.1 --no-access-log` from this directory using the project virtual environment. The API exposes Swagger at `/docs`.

`requirements.txt` contains core dependency ranges. `requirements.lock.txt` records the installed core environment. `requirements-ai.txt` remains separate for later phases. See [authentication](../docs/AUTHENTICATION.md) and [progress](../docs/DEVELOPMENT_PROGRESS.md).
