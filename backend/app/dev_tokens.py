"""Local mock token utility. Never used by the deployed API."""

import argparse
import secrets
from pathlib import Path

from app.core.config import ROOT, Settings
from app.core.security import issue_mock_token
from app.repositories.mock import MOCK_USERS


def main() -> None:
    parser = argparse.ArgumentParser(description='Manage local mock authentication')
    parser.add_argument('identity', choices=['init', *MOCK_USERS])
    args = parser.parse_args()
    if args.identity == 'init':
        target: Path = ROOT / '.env'
        try:
            with target.open('x', encoding='utf-8') as stream:
                stream.write('APP_ENV=local\nAI_MODE=mock\nENABLE_PAID_LLM=false\n')
                stream.write(f'MOCK_JWT_SECRET={secrets.token_urlsafe(48)}\n')
        except FileExistsError:
            parser.error('.env already exists; add a random MOCK_JWT_SECRET of at least 32 characters to it.')
        print('Created local .env with a generated mock signing secret.')
        return
    settings = Settings()
    if settings.auth_mode != 'mock' or settings.persistence_mode != 'memory':
        parser.error('Local tokens require AUTH_MODE=mock and PERSISTENCE_MODE=memory.')
    if not settings.mock_jwt_secret:
        parser.error('Initialize .env or configure MOCK_JWT_SECRET before issuing a token.')
    print(issue_mock_token(MOCK_USERS[args.identity], settings.mock_jwt_secret.get_secret_value(),
                           settings.mock_jwt_issuer, settings.mock_jwt_audience))


if __name__ == '__main__':
    main()
