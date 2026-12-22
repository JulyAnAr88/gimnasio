"""usuario_secciones: permisos por seccion del backoffice

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-10-12 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'usuario_secciones',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('id_usuario', sa.Integer(), nullable=False),
        sa.Column('seccion', sa.String(length=40), nullable=False),
        sa.Column('permitido', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['id_usuario'], ['usuarios.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id_usuario', 'seccion', name='uq_usuario_seccion'),
    )


def downgrade():
    op.drop_table('usuario_secciones')
