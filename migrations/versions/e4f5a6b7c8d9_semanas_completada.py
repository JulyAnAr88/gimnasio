"""semanas.completada: cierre por ejercicio y semana

Revision ID: e4f5a6b7c8d9
Revises: d3c4e5f6a7b8
Create Date: 2026-10-08
"""
from alembic import op
import sqlalchemy as sa

revision = 'e4f5a6b7c8d9'
down_revision = 'd3c4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('semanas', sa.Column('completada', sa.Boolean(),
                                       nullable=False, server_default=sa.false()))
    # Las semanas con valores cargados por el entrenador pasan a estar pendientes
    # de cierre (el socio debe confirmar cada semana con el check).
    op.execute('UPDATE semanas SET completada = false')


def downgrade():
    op.drop_column('semanas', 'completada')
