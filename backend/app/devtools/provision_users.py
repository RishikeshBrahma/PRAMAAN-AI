"""Create local development identities or map existing Auth users to profiles."""
import argparse
import secrets
from uuid import UUID, uuid4

import httpx
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.database.engine import make_engine, make_session_factory
from app.devtools.vault import VAULT_PATH, load_vault, save_vault
from app.models.persistence import ProfileRow

ROLES = {'administrator': 'admin', 'supervisor': 'supervisor', 'worker': 'worker', 'expert': 'expert',
         'other-worker': 'worker', 'other-supervisor': 'supervisor'}


def require_development(settings: Settings) -> None:
    if settings.app_env not in {'local', 'test'} or settings.auth_mode != 'supabase' or settings.persistence_mode != 'postgres':
        raise RuntimeError('Development provisioning requires local or test Supabase and PostgreSQL mode.')


def admin_headers(settings: Settings) -> dict[str, str]:
    key = settings.supabase_service_role_key.get_secret_value()
    return {'apikey': key, 'Authorization': 'Bearer ' + key}


def verify_auth_user(client: httpx.Client, settings: Settings, user_id: UUID) -> None:
    response = client.get(f'{settings.supabase_url.rstrip("/")}/auth/v1/admin/users/{user_id}', headers=admin_headers(settings))
    if response.status_code != 200 or response.json().get('id') != str(user_id):
        raise RuntimeError('Supabase Auth user could not be verified.')


def map_profile(factory, user_id: UUID, role: str, name: str) -> None:
    with factory.begin() as db:
        existing = db.get(ProfileRow, user_id)
        if existing:
            if existing.role != role:
                raise RuntimeError('An existing profile has a different role. No change was made.')
            return
        db.add(ProfileRow(id=user_id, role=role, display_name=name[:200]))


def sign_in(client: httpx.Client, settings: Settings, record: dict) -> dict:
    response = client.post(f'{settings.supabase_url.rstrip("/")}/auth/v1/token', params={'grant_type': 'password'},
                           headers={'apikey': settings.supabase_publishable_key.get_secret_value()},
                           json={'email': record['email'], 'password': record['password']})
    if response.status_code != 200:
        raise RuntimeError(f'Password sign-in failed with HTTP {response.status_code}.')
    result = response.json()
    if not result.get('access_token') or not result.get('user', {}).get('id'):
        raise RuntimeError('Password sign-in did not return a session.')
    return result


def create_or_resume(settings: Settings, client: httpx.Client, factory) -> None:
    if VAULT_PATH.exists():
        vault = load_vault()
        if vault['project'] != settings.supabase_url.rstrip('/'):
            raise RuntimeError('The credential vault belongs to a different Supabase project.')
        records = vault['users']
    else:
        records = {label: {'email': f'pramaan-dev-{label}-{uuid4().hex}@example.com',
                           'password': secrets.token_urlsafe(40) + 'aA1!', 'id': None} for label in ROLES}
        vault = {'project': settings.supabase_url.rstrip('/'), 'users': records}
        save_vault(vault, create=True)
    for label, role in ROLES.items():
        record = records[label]
        if not record['id']:
            # A previous request may have succeeded before its response was received.
            try:
                result = sign_in(client, settings, record)
                user_id = UUID(result['user']['id'])
            except RuntimeError as exc:
                if 'HTTP 400' not in str(exc) and 'HTTP 401' not in str(exc):
                    raise
                response = client.post(f'{settings.supabase_url.rstrip("/")}/auth/v1/admin/users',
                                       headers=admin_headers(settings), json={'email': record['email'],
                                       'password': record['password'], 'email_confirm': True})
                if response.status_code not in (200, 201):
                    raise RuntimeError(f'Auth user creation failed with HTTP {response.status_code}.') from None
                user_id = UUID(response.json()['id'])
            record['id'] = str(user_id)
            save_vault(vault)
        user_id = UUID(record['id'])
        verify_auth_user(client, settings, user_id)
        map_profile(factory, user_id, role, 'PRAMAAN development ' + label)


def main() -> None:
    parser = argparse.ArgumentParser(description='Provision local development profiles securely')
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('create-dev-users')
    create.add_argument('--confirm-dev-project', action='store_true', required=True,
                        help='Confirm the configured Supabase project is intended for development users')
    mapping = sub.add_parser('map-user')
    mapping.add_argument('--user-id', type=UUID, required=True)
    mapping.add_argument('--role', choices=['administrator', 'admin', 'supervisor', 'worker', 'expert'], required=True)
    mapping.add_argument('--name', required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = get_settings()
        require_development(settings)
        engine = make_engine(settings)
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            factory = make_session_factory(engine)
            if args.command == 'map-user':
                if not args.name.strip() or len(args.name) > 200:
                    raise RuntimeError('Profile name must contain 1 to 200 characters.')
                verify_auth_user(client, settings, args.user_id)
                map_profile(factory, args.user_id, 'admin' if args.role == 'administrator' else args.role, args.name)
                print('Profile mapping verified.')
            else:
                create_or_resume(settings, client, factory)
                print(f'Development identities and profile mappings verified: {len(ROLES)}.')
    except Exception as exc:
        # Never emit exception messages from HTTP or database clients.
        print(f'Provisioning failed ({type(exc).__name__}). Check configuration and rerun to resume.')
        raise SystemExit(1) from None
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == '__main__':
    main()
