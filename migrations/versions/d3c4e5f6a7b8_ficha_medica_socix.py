"""ficha médica completada por el socio

Revision ID: d3c4e5f6a7b8
Revises: c2b3d4e5f6a7
Create Date: 2026-10-08
"""
from alembic import op
import sqlalchemy as sa

revision = 'd3c4e5f6a7b8'
down_revision = 'c2b3d4e5f6a7'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('socix', sa.Column('ficha_medica_completa', sa.Boolean(),
                                     nullable=False, server_default=sa.false()))
    op.add_column('socix', sa.Column('fecha_ficha_medica', sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column('socix', 'fecha_ficha_medica')
    op.drop_column('socix', 'ficha_medica_completa')
