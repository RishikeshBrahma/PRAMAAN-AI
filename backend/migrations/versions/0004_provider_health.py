"""Add persistent provider health and transition events."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0004_provider_health'
down_revision = '0003_history_guard'
branch_labels = None
depends_on = None
S = 'pramaan'
TZ = sa.DateTime(timezone=True)


def upgrade():
    op.create_table('provider_health',
        sa.Column('provider', sa.String(20), primary_key=True),
        sa.Column('model', sa.String(80), primary_key=True),
        sa.Column('capability', sa.String(20), primary_key=True),
        sa.Column('status', sa.String(24), nullable=False),
        sa.Column('last_success_at', TZ), sa.Column('last_failure_at', TZ),
        sa.Column('consecutive_failures', sa.Integer, nullable=False),
        sa.Column('failure_reason', sa.String(40)), sa.Column('cooldown_until', TZ),
        sa.Column('updated_at', TZ, nullable=False), sa.Column('generation', sa.Integer, nullable=False),
        sa.Column('probe_token', postgresql.UUID(as_uuid=True)), sa.Column('probe_until', TZ),
        sa.CheckConstraint("status IN ('AVAILABLE','RATE_LIMITED','QUOTA_EXHAUSTED','DEGRADED','AUTH_FAILED','DISABLED')", name='ck_provider_status'),
        sa.CheckConstraint('consecutive_failures >= 0 AND generation >= 0', name='ck_provider_generation'), schema=S)
    op.create_table('provider_health_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('provider', sa.String(20), nullable=False),
        sa.Column('model', sa.String(80), nullable=False),
        sa.Column('capability', sa.String(20), nullable=False),
        sa.Column('previous_status', sa.String(24), nullable=False),
        sa.Column('status', sa.String(24), nullable=False),
        sa.Column('event', sa.String(40), nullable=False), sa.Column('reason', sa.String(40)),
        sa.Column('created_at', TZ, nullable=False), schema=S)
    op.create_index('ix_provider_health_events_scope', 'provider_health_events',
                    ['provider', 'model', 'capability', 'created_at'], schema=S)
    for table in ('provider_health', 'provider_health_events'):
        op.execute(f'ALTER TABLE pramaan.{table} ENABLE ROW LEVEL SECURITY')
        op.execute(f'REVOKE ALL ON TABLE pramaan.{table} FROM PUBLIC')
    op.execute("""DO $$ DECLARE r text; BEGIN
        FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                EXECUTE format('REVOKE ALL ON TABLE pramaan.provider_health, pramaan.provider_health_events FROM %I', r);
            END IF;
        END LOOP;
    END $$""")
    op.execute('CREATE TRIGGER provider_events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON pramaan.provider_health_events '
               'FOR EACH STATEMENT EXECUTE FUNCTION pramaan.reject_audit_change()')


def downgrade():
    raise RuntimeError('Downgrades require a separately reviewed data-retention migration.')
