"""Add immutable observation history and intelligence snapshots."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0002_intelligence'
down_revision = '0001_foundation'
branch_labels = None
depends_on = None
S = 'pramaan'
U = postgresql.UUID(as_uuid=True)
J = postgresql.JSONB()
TZ = sa.DateTime(timezone=True)


def upgrade():
    op.add_column('evidence', sa.Column('quality', J, nullable=True), schema=S)
    op.create_table('observations',
        sa.Column('id', U, primary_key=True),
        sa.Column('session_id', U, sa.ForeignKey('pramaan.task_sessions.id'), nullable=False),
        sa.Column('field_key', sa.String(100), nullable=False),
        sa.Column('revision', sa.Integer, nullable=False),
        sa.Column('supersedes_id', U, sa.ForeignKey('pramaan.observations.id')),
        sa.Column('payload', J, nullable=False),
        sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('session_id', 'field_key', 'revision', name='uq_observation_revision'),
        sa.CheckConstraint('revision > 0', name='ck_observation_revision'), schema=S)
    op.create_table('intelligence_snapshots',
        sa.Column('session_id', U, sa.ForeignKey('pramaan.task_sessions.id'), primary_key=True),
        sa.Column('revision', sa.Integer, primary_key=True),
        sa.Column('payload', J, nullable=False),
        sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('revision > 0', name='ck_snapshot_revision'), schema=S)
    op.execute("""CREATE FUNCTION pramaan.reject_intelligence_change() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Intelligence history is immutable'; END; $$""")
    for table in ('observations', 'intelligence_snapshots'):
        op.execute(f'ALTER TABLE pramaan.{table} ENABLE ROW LEVEL SECURITY')
        op.execute(f'REVOKE ALL ON TABLE pramaan.{table} FROM PUBLIC')
        op.execute(f'CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON pramaan.{table} '
                   'FOR EACH ROW EXECUTE FUNCTION pramaan.reject_intelligence_change()')


def downgrade():
    raise RuntimeError('Downgrade requires a separately reviewed data-retention migration.')
