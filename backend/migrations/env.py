from alembic import context

from app.core.config import get_settings
from app.database.engine import make_engine
from app.models.persistence import Base


def include_name(name, type_, parent_names):
    if type_ == 'schema':
        return name == 'pramaan'
    return True


def run_migrations(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, include_schemas=True,
                      version_table='pramaan_alembic_version', compare_type=True, include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError('Offline migrations are disabled. Use a verified PostgreSQL connection.')
elif context.config.attributes.get('connection') is not None:
    run_migrations(context.config.attributes['connection'])
else:
    engine = make_engine(get_settings())
    try:
        with engine.connect() as connection:
            run_migrations(connection)
    finally:
        engine.dispose()
