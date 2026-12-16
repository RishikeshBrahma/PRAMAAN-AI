"""Run real development sign-in and API authorization checks without printing secrets."""
import logging
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import UUID

import httpx
import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.database.engine import make_engine
from app.devtools.provision_users import ROLES, require_development, sign_in
from app.devtools.vault import load_vault
from app.main import create_app
from app.repositories.postgres import PostgresTaskRepository
from app.storage.private import MemoryEvidenceStorage


class VerificationFailure(Exception):
    pass


def check(condition: bool, label: str) -> None:
    if not condition:
        raise VerificationFailure(label)
    print(f'{label}=PASS')


def main() -> None:
    for name in ('httpx', 'httpx2', 'httpcore'):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    engine = None
    try:
        settings = get_settings()
        require_development(settings)
        vault = load_vault()
        if vault['project'] != settings.supabase_url.rstrip('/'):
            raise VerificationFailure('vault_project_match')
        tokens = {}
        with httpx.Client(timeout=15, follow_redirects=False) as http:
            for label in ROLES:
                record = vault['users'][label]
                result = sign_in(http, settings, record)
                check(result['user']['id'] == record['id'], f'{label}_sign_in')
                tokens[label] = result['access_token']

        engine = make_engine(settings)
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint')
                repo = PostgresTaskRepository(factory, allow_simulated=True)
                app = create_app(settings, repository=repo, storage=MemoryEvidenceStorage())
                with TestClient(app) as client:
                    def headers(label, key=None):
                        value = {'Authorization': 'Bearer ' + tokens[label]}
                        if key:
                            value['Idempotency-Key'] = key
                        return value

                    for label, role in ROLES.items():
                        subject = app.state.verifier.subject(tokens[label])
                        check(subject == UUID(vault['users'][label]['id']), f'{label}_jwt')
                        response = client.get('/api/v1/me', headers=headers(label))
                        check(response.status_code == 200 and response.json()['role'] == role, f'{label}_profile_role')
                    template = next(t for t in repo.templates() if t.simulated)
                    body = {'template_id': str(template.id), 'site': 'Synthetic auth verification', 'priority': 'low'}
                    denied = client.post('/api/v1/work-orders', headers=headers('worker', 'denied'), json=body)
                    check(denied.status_code == 403, 'worker_create_denied')
                    created = client.post('/api/v1/work-orders', headers=headers('supervisor', 'auth-create'), json=body)
                    check(created.status_code == 201, 'supervisor_create')
                    order_id = created.json()['id']
                    assigned = client.post(f'/api/v1/work-orders/{order_id}/assign', headers=headers('supervisor', 'auth-assign'),
                                           json={'worker_id': vault['users']['worker']['id']})
                    check(assigned.status_code == 200, 'supervisor_assign')
                    denied = client.post(f'/api/v1/work-orders/{order_id}/start', headers=headers('other-worker', 'denied-start'))
                    check(denied.status_code == 404, 'other_worker_start_denied')
                    started = client.post(f'/api/v1/work-orders/{order_id}/start', headers=headers('worker', 'auth-start'))
                    check(started.status_code == 200, 'assigned_worker_start')
                    session_id = started.json()['id']
                    path = f'/api/v1/sessions/{session_id}'
                    for label, expected in [('worker', 200), ('supervisor', 200), ('administrator', 200),
                                            ('other-worker', 404), ('other-supervisor', 404), ('expert', 404)]:
                        check(client.get(path, headers=headers(label)).status_code == expected, f'{label}_session_access')
                    check(client.get(path).status_code == 401, 'anonymous_denied')
                    claims = jwt.decode(tokens['worker'], options={'verify_signature': False})
                    future = datetime.fromtimestamp(claims['exp'] + 1, timezone.utc)
                    class FutureDatetime(datetime):
                        @classmethod
                        def now(cls, tz=None):
                            return future if tz else future.replace(tzinfo=None)
                    with patch('jwt.api_jwt.datetime', FutureDatetime):
                        check(client.get('/api/v1/me', headers=headers('worker')).status_code == 401, 'expired_token_denied')
            finally:
                transaction.rollback()
        print('Verification completed. Synthetic workflow changes rolled back.')
    except VerificationFailure as exc:
        print(f'Verification failed: {exc.args[0]}')
        raise SystemExit(1) from None
    except Exception as exc:
        print(f'Verification failed ({type(exc).__name__}).')
        raise SystemExit(1) from None
    finally:
        if engine:
            engine.dispose()


if __name__ == '__main__':
    main()
