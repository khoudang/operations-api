"""Initial asset register."""
from alembic import op
import sqlalchemy as sa
revision = '001'
down_revision = None

def upgrade():
    op.create_table('assets',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('asset_key', sa.String(40), nullable=False, unique=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('location', sa.String(120), nullable=False, server_default=''))

def downgrade():
    op.drop_table('assets')
