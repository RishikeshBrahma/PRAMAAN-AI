"""Database-authorized operator commands for a single provider scope."""
import argparse
from dataclasses import asdict
from datetime import datetime
import json

from app.ai.providers.health import HealthRegistry, Scope
from app.ai.providers.health_postgres import PostgresHealthStore
from app.core.config import get_settings
from app.database.engine import make_engine, make_session_factory


def main() -> int:
    parser = argparse.ArgumentParser(description='Inspect or change provider health using the configured database role.')
    parser.add_argument('command', choices=['status', 'reset', 'disable'])
    parser.add_argument('--provider', required=True, choices=['groq', 'gemini', 'openai', 'sarvam', 'freemodel'])
    parser.add_argument('--model', required=True, help='Model identifier only')
    parser.add_argument('--capability', required=True, choices=['text', 'vision', 'stt', 'tts', 'all'])
    args = parser.parse_args()
    engine = None
    try:
        scope = Scope(args.provider, args.model, args.capability)
        engine = make_engine(get_settings())
        registry = HealthRegistry(PostgresHealthStore(make_session_factory(engine)))
        if args.command != 'status':
            registry.admin(scope, disabled=args.command == 'disable')
        state = asdict(registry.inspect(scope))
        print(json.dumps(state, default=lambda value: value.isoformat() if isinstance(value, datetime) else str(value)))
        return 0
    except Exception:
        print('Provider health operation failed. Check configuration and database access.')
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == '__main__':
    raise SystemExit(main())
