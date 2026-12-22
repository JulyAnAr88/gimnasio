"""clave de negocio de rutinas: mes + numero, nombre opcional

Revision ID: c2b3d4e5f6a7
Revises: b1a2c3d4e5f6
Create Date: 2026-10-08
"""
from alembic import op
import sqlalchemy as sa

revision = 'c2b3d4e5f6a7'
down_revision = 'b1a2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column('rutinas', 'nombre', existing_type=sa.String(length=150), nullable=True)
    op.add_column('rutinas', sa.Column('mes', sa.Integer(), nullable=True))
    op.add_column('rutinas', sa.Column('numero', sa.Integer(), nullable=True))
    op.create_unique_constraint('uq_rutina_socix_mes_numero', 'rutinas', ['id_socix', 'mes', 'numero'])


def downgrade():
    op.drop_constraint('uq_rutina_socix_mes_numero', 'rutinas', type_='unique')
    op.execute("UPDATE rutinas SET nombre = '' WHERE nombre IS NULL")
    op.alter_column('rutinas', 'nombre', existing_type=sa.String(length=150), nullable=False)
    op.drop_column('rutinas', 'numero')
    op.drop_column('rutinas', 'mes')
