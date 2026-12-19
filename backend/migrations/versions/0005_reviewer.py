"""Add an optional, explicitly assigned expert reviewer."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005_reviewer'
down_revision = '0004_provider_health'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('work_orders', sa.Column('reviewer_id', postgresql.UUID(as_uuid=True), nullable=True), schema='pramaan')
    op.create_foreign_key('fk_order_reviewer', 'work_orders', 'profiles', ['reviewer_id'], ['id'],
                          source_schema='pramaan', referent_schema='pramaan')


def downgrade():
    raise RuntimeError('Reviewer access changes require a separately reviewed migration.')
