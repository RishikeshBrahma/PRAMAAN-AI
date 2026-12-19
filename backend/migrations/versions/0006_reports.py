"""Add immutable submitted dossiers and expert reviews."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0006_reports'
down_revision = '0005_reviewer'
branch_labels = None
depends_on = None


def upgrade():
    uid = postgresql.UUID(as_uuid=True)
    op.create_table('reports', sa.Column('id', uid, primary_key=True),
        sa.Column('session_id', uid, sa.ForeignKey('pramaan.task_sessions.id'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False), sa.Column('payload', postgresql.JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('session_id', 'version'), sa.CheckConstraint('version > 0'), schema='pramaan')
    op.create_table('expert_reviews', sa.Column('id', uid, primary_key=True),
        sa.Column('report_id', uid, sa.ForeignKey('pramaan.reports.id'), nullable=False, unique=True),
        sa.Column('session_id', uid, sa.ForeignKey('pramaan.task_sessions.id'), nullable=False),
        sa.Column('reviewer_id', uid, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('payload', postgresql.JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False), schema='pramaan')
    for table in ('reports', 'expert_reviews'):
        op.execute(f'ALTER TABLE pramaan.{table} ENABLE ROW LEVEL SECURITY')
        op.execute(f'REVOKE ALL ON TABLE pramaan.{table} FROM PUBLIC')
        op.execute(f'CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON pramaan.{table} '
                   'FOR EACH ROW EXECUTE FUNCTION pramaan.reject_intelligence_change()')
        op.execute(f'CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON pramaan.{table} '
                   'FOR EACH STATEMENT EXECUTE FUNCTION pramaan.reject_intelligence_change()')
    op.execute("""DO $$ DECLARE r text; BEGIN
      FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
          EXECUTE format('REVOKE ALL ON TABLE pramaan.reports, pramaan.expert_reviews FROM %I', r);
        END IF;
      END LOOP;
    END $$""")


def downgrade():
    raise RuntimeError('Dossier history requires a separately reviewed retention migration.')
