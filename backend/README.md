# Backend

Run `python -m uvicorn app.main:app --host 127.0.0.1 --no-access-log` from this directory with the project virtual environment activated. Swagger is available at `/docs`.

The application supports PostgreSQL and Supabase authentication and private storage. Local tests can use the in-memory repository and mock JWTs. See [authentication](../docs/AUTHENTICATION.md), [development progress](../docs/DEVELOPMENT_PROGRESS.md) and the root README for configuration and commands.

`requirements.txt` contains core dependency ranges. `requirements.lock.txt` records the resolved core environment. `requirements-ai.txt` remains separate for later phases.
