from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


def make_engine(settings: Settings) -> Engine:
    if not settings.database_url:
        raise ValueError('DATABASE_URL is required')
    try:
        url = make_url(settings.database_url.get_secret_value())
        if url.drivername not in {'postgres', 'postgresql', 'postgresql+psycopg'}:
            raise ValueError('Unsupported database driver')
        remote = url.host not in {None, 'localhost', '127.0.0.1', '::1'}
        if remote and url.query.get('sslmode') not in {None, 'require', 'verify-ca', 'verify-full'}:
            raise ValueError('Remote PostgreSQL requires TLS')
        url = url.set(drivername='postgresql+psycopg')
        options = {'connect_timeout': 10, 'prepare_threshold': None}
        if remote and 'sslmode' not in url.query:
            options['sslmode'] = 'require'
        return create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args=options)
    except Exception:
        raise ValueError('Invalid PostgreSQL configuration') from None


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
