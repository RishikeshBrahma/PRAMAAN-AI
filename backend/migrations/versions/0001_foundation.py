"""Create the PRAMAAN foundation schema and private tables."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001_foundation'
down_revision = None
branch_labels = None
depends_on = None
S = 'pramaan'
UUID = postgresql.UUID(as_uuid=True)
JSON = postgresql.JSONB()
TZ = sa.DateTime(timezone=True)


def upgrade():
    op.execute('CREATE SCHEMA pramaan')
    op.create_table('profiles',
        sa.Column('id', UUID, primary_key=True), sa.Column('role', sa.String(20), nullable=False),
        sa.Column('display_name', sa.String(200)), sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('admin','supervisor','worker','expert')", name='ck_profile_role'), schema=S)
    op.create_table('task_templates',
        sa.Column('id', UUID, primary_key=True), sa.Column('version', sa.Integer, nullable=False),
        sa.Column('name', sa.String(200), nullable=False), sa.Column('simulated', sa.Boolean, nullable=False),
        sa.Column('approved', sa.Boolean, nullable=False), sa.Column('fields', JSON, nullable=False),
        sa.Column('rules', JSON, nullable=False), sa.Column('actions', JSON, nullable=False), schema=S)
    op.create_table('work_orders',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('template_id', UUID, sa.ForeignKey('pramaan.task_templates.id'), nullable=False),
        sa.Column('created_by', UUID, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('site', sa.String(200), nullable=False), sa.Column('priority', sa.String(20), nullable=False),
        sa.Column('due_at', TZ), sa.Column('status', sa.String(30), nullable=False),
        sa.Column('revision', sa.Integer, nullable=False),
        sa.CheckConstraint("priority IN ('low','medium','high')", name='ck_order_priority'),
        sa.CheckConstraint('revision > 0', name='ck_order_revision'), schema=S)
    op.create_table('task_assignments',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('order_id', UUID, sa.ForeignKey('pramaan.work_orders.id'), nullable=False),
        sa.Column('worker_id', UUID, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('assigned_by', UUID, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('active', sa.Boolean, nullable=False), sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False), schema=S)
    op.create_index('uq_active_assignment', 'task_assignments', ['order_id'], unique=True, schema=S,
                    postgresql_where=sa.text('active'))
    op.create_index('ix_assignment_worker_active', 'task_assignments', ['worker_id', 'active'], schema=S)
    op.create_table('task_sessions',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('order_id', UUID, sa.ForeignKey('pramaan.work_orders.id'), nullable=False, unique=True),
        sa.Column('worker_id', UUID, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('status', sa.String(30), nullable=False), sa.Column('revision', sa.Integer, nullable=False),
        sa.Column('completed', sa.Integer, nullable=False), sa.Column('required', sa.Integer, nullable=False),
        sa.Column('next_action', JSON), sa.Column('issues', JSON, nullable=False), schema=S)
    op.create_table('evidence',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('session_id', UUID, sa.ForeignKey('pramaan.task_sessions.id'), nullable=False),
        sa.Column('actor_id', UUID, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('modality', sa.String(20), nullable=False), sa.Column('status', sa.String(20), nullable=False),
        sa.Column('object_key', sa.Text, nullable=False, unique=True), sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('mime', sa.String(100), nullable=False), sa.Column('size_bytes', sa.Integer, nullable=False),
        sa.Column('idempotency_key', sa.String(200), nullable=False),
        sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('session_id', 'idempotency_key', name='uq_evidence_request'),
        sa.CheckConstraint('size_bytes > 0', name='ck_evidence_size'), schema=S)
    op.create_index('ix_evidence_session_id', 'evidence', ['session_id'], schema=S)
    op.create_table('idempotency_keys',
        sa.Column('actor_id', UUID, sa.ForeignKey('pramaan.profiles.id'), primary_key=True),
        sa.Column('operation', sa.String(80), primary_key=True), sa.Column('key', sa.String(200), primary_key=True),
        sa.Column('fingerprint', sa.String(64), nullable=False), sa.Column('response', JSON, nullable=False),
        sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False), schema=S)
    op.create_table('audit_events',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('actor_id', UUID, sa.ForeignKey('pramaan.profiles.id'), nullable=False),
        sa.Column('action', sa.String(80), nullable=False), sa.Column('references', JSON, nullable=False),
        sa.Column('created_at', TZ, server_default=sa.func.now(), nullable=False), schema=S)
    op.create_index('ix_pramaan_audit_created_at', 'audit_events', ['created_at'], schema=S)
    for table in ('profiles', 'task_templates', 'work_orders', 'task_assignments', 'task_sessions', 'evidence', 'idempotency_keys', 'audit_events'):
        op.execute(f'ALTER TABLE pramaan.{table} ENABLE ROW LEVEL SECURITY')
        op.execute(f'REVOKE ALL ON TABLE pramaan.{table} FROM PUBLIC')
    op.execute('REVOKE ALL ON SCHEMA pramaan FROM PUBLIC')
    op.execute('REVOKE ALL ON TABLE public.pramaan_alembic_version FROM PUBLIC')
    op.execute("""DO $$ DECLARE r text; BEGIN
        FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                EXECUTE format('REVOKE ALL ON SCHEMA pramaan FROM %I', r);
                EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA pramaan FROM %I', r);
                EXECUTE format('REVOKE ALL ON TABLE public.pramaan_alembic_version FROM %I', r);
            END IF;
        END LOOP;
    END $$""")
    op.execute("""CREATE FUNCTION pramaan.reject_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Audit events are append only'; END $$""")
    op.execute('CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON pramaan.audit_events FOR EACH STATEMENT EXECUTE FUNCTION pramaan.reject_audit_change()')


def downgrade():
    raise RuntimeError('Destructive downgrades require a separately reviewed migration.')
