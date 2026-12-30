"""Loopback-only synthetic workspace. No project .env, database or hosted clients.

Run from the repository root: .venv/Scripts/python -m evaluation.local_workspace
This is a development launcher, never a production authentication mechanism.
"""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT)]


def create_workspace():
    # Block external sockets before importing the application's default app.
    import evaluation.offline_guard  # noqa: F401
    os.environ.update(APP_ENV='test', AUTH_MODE='mock', PERSISTENCE_MODE='memory', DATABASE_URL='',
        AI_MODE='mock', ENABLE_LIVE_LLM='false', ENABLE_LIVE_SPEECH='false', ENABLE_LIVE_VISION='false',
        ENABLE_PAID_LLM='false', ENABLE_FREEMODEL='false', ENABLE_FUTURE_AGI='false',
        ENABLE_TRAJECTDB_TRACING='false')
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response
    from fastapi.testclient import TestClient
    from pydantic import BaseModel, ConfigDict
    from typing import Literal
    from app.core.config import Settings
    from app.core.security import issue_mock_token
    from app.main import create_app
    from app.repositories.mock import MOCK_USERS
    from app.task_packs.simulated.rectangle import RECTANGLE_ID
    from evaluation.multimodal_scenario import (SECRET, Scenario, SyntheticOCR, registrations,
                                               wav_fixture, image_fixture, pdf_fixture)
    from evaluation.dossier_scenario import begin

    # Passing every default prevents ambient environment values from enabling services.
    values = {name: field.get_default(call_default_factory=True) for name, field in Settings.model_fields.items()}
    values.update(app_env='local', mock_jwt_secret=SECRET, enable_local_ocr=True, log_level='WARNING',
                  cors_allowed_origins=['http://127.0.0.1:5189', 'http://localhost:5189'])
    settings = Settings(_env_file=None, **values)
    app = create_app(settings, provider_registrations=registrations())
    app.state.image_service.ocr = SyntheticOCR()

    @app.middleware('http')
    async def loopback_only(request: Request, call_next):
        if (request.url.hostname not in {'127.0.0.1', 'localhost', 'testserver'}
            or request.client and request.client.host not in {'127.0.0.1', '::1', 'testclient'}
            or request.headers.get('origin') not in {None, *settings.cors_allowed_origins}):
            return JSONResponse({'code': 'local_only'}, status_code=403)
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response

    class LocalIdentity(BaseModel):
        model_config = ConfigDict(extra='forbid')
        role: Literal['worker', 'supervisor', 'expert', 'admin']

    # These routes exist only in this launcher; no production auth bypass is installed.
    @app.post('/api/v1/local/session', include_in_schema=False)
    def local_session(body: LocalIdentity):
        return {'mode': 'local-synthetic', 'access_token': issue_mock_token(MOCK_USERS[body.role], SECRET,
                settings.mock_jwt_issuer, settings.mock_jwt_audience)}

    samples = {'audio.wav': (wav_fixture(), 'audio/wav'), 'image.png': (image_fixture(), 'image/png'),
               'document.pdf': (pdf_fixture(), 'application/pdf')}

    @app.get('/api/v1/local/fixtures/{name}', include_in_schema=False)
    def fixture(name: str):
        if name not in samples:
            return Response(status_code=404)
        data, mime = samples[name]
        return Response(data, media_type=mime, headers={'Content-Disposition': f'attachment; filename="synthetic-{name}"'})

    # Seed through the existing API, including immutable report submission.
    client = TestClient(app)
    submitted = begin(client, settings)
    scenario = Scenario(client, settings)
    order = scenario.call('POST', '/work-orders', 'supervisor', 'local-order', expected=201,
        json={'template_id': str(RECTANGLE_ID), 'site': 'Synthetic capture practice', 'priority': 'low'})
    scenario.call('POST', f"/work-orders/{order['id']}/assign", 'supervisor', 'local-worker',
                  json={'worker_id': str(MOCK_USERS['worker'])})
    scenario.call('POST', f"/work-orders/{order['id']}/reviewer", 'supervisor', 'local-expert',
                  json={'reviewer_id': str(MOCK_USERS['expert'])})
    app.state.local_fixture = {'submitted': submitted, 'practice_order': order['id']}
    client.close()
    return app


if __name__ == '__main__':
    import uvicorn
    app = create_workspace()
    print('Local synthetic workspace: http://127.0.0.1:8011 | memory only | mock AI | external sockets blocked')
    uvicorn.run(app, host='127.0.0.1', port=8011, access_log=False, log_level='warning')
