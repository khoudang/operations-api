"""Add relational maintenance orders without changing populated assets."""
from alembic import op
import sqlalchemy as sa
revision = '002'
down_revision = '001'

def upgrade():
    op.create_table('work_orders',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('asset_id', sa.Integer, sa.ForeignKey('assets.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('title', sa.String(120), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('priority', sa.String(20), nullable=False, server_default='normal'),
        sa.Column('notes', sa.String(2000), nullable=False, server_default=''),
        sa.CheckConstraint("status IN ('open','in_progress','done')", name='valid_status'),
        sa.CheckConstraint("priority IN ('low','normal','high')", name='valid_priority'))
    op.create_index('ix_work_orders_asset_id', 'work_orders', ['asset_id'])

def downgrade():
    op.drop_table('work_orders')
