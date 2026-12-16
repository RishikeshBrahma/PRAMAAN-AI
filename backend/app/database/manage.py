"""Explicit, create-only operator commands for application profiles and fixtures."""
import argparse
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.database.engine import make_engine, make_session_factory
from app.models.persistence import ProfileRow, TemplateRow
from app.repositories.mock import InMemoryTaskRepository, MOCK_TEMPLATE_ID


def main() -> None:
    parser = argparse.ArgumentParser(description='Manage PRAMAAN records without changing existing rows')
    sub = parser.add_subparsers(dest='command', required=True)
    profile = sub.add_parser('create-profile')
    profile.add_argument('id', type=UUID, help='Supabase Auth user UUID')
    profile.add_argument('role', choices=['admin', 'supervisor', 'worker', 'expert'])
    profile.add_argument('--name', required=True)
    sub.add_parser('seed-synthetic')
    args = parser.parse_args()
    settings = get_settings()
    if args.command == 'seed-synthetic' and settings.app_env not in {'local', 'test'}:
        parser.error('Synthetic templates are restricted to local and test environments.')
    engine = make_engine(settings)
    try:
        with make_session_factory(engine).begin() as db:
            if args.command == 'create-profile':
                if len(args.name) > 200:
                    parser.error('Name must contain at most 200 characters.')
                db.add(ProfileRow(id=args.id, role=args.role, display_name=args.name))
            else:
                t = InMemoryTaskRepository().templates()[0]
                db.add(TemplateRow(id=MOCK_TEMPLATE_ID, version=t.version, name=t.name, simulated=True,
                                   approved=False, fields=t.fields, rules=t.rules, actions=t.actions))
    except IntegrityError:
        parser.error('Record already exists or violates a database constraint. No existing record was changed.')
    finally:
        engine.dispose()
    print('Record created.')


if __name__ == '__main__':
    main()
