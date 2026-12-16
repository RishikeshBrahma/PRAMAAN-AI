"""Protect immutable intelligence history against truncation and client grants."""
from alembic import op

revision = '0003_history_guard'
down_revision = '0002_intelligence'
branch_labels = None
depends_on = None


def upgrade():
    for table in ('observations', 'intelligence_snapshots'):
        op.execute(f'CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON pramaan.{table} '
                   'FOR EACH STATEMENT EXECUTE FUNCTION pramaan.reject_intelligence_change()')
    op.execute("""DO $$ DECLARE r text; BEGIN
        FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                EXECUTE format('REVOKE ALL ON TABLE pramaan.observations, pramaan.intelligence_snapshots FROM %I', r);
            END IF;
        END LOOP;
    END $$""")


def downgrade():
    raise RuntimeError('Downgrades require a separately reviewed data-retention migration.')
