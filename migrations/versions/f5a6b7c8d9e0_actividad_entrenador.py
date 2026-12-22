"""actividades_grupales: entrenador a cargo

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
Create Date: 2026-10-08
"""
from alembic import op
import sqlalchemy as sa

revision = 'f5a6b7c8d9e0'
down_revision = 'e4f5a6b7c8d9'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('actividades_grupales', sa.Column('id_entrenador', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_actividades_grupales_entrenadores', 'actividades_grupales',
                          'entrenadores', ['id_entrenador'], ['id'])


def downgrade():
    op.drop_constraint('fk_actividades_grupales_entrenadores', 'actividades_grupales',
                       type_='foreignkey')
    op.drop_column('actividades_grupales', 'id_entrenador')
