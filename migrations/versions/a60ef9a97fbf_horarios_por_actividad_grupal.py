"""horarios por actividad grupal

Revision ID: a60ef9a97fbf
Revises: 8d33ee1daaa7
Create Date: 2026-10-02 18:40:48.442713

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a60ef9a97fbf'
down_revision = '8d33ee1daaa7'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('horarios', sa.Column('actividad_grupal_id', sa.Integer(), nullable=False))
    op.add_column('horarios', sa.Column('orden', sa.Integer(), nullable=False, server_default='0'))
    op.alter_column('horarios', 'orden', server_default=None)
    op.drop_constraint('horarios_disciplina_id_fkey', 'horarios', type_='foreignkey')
    op.create_foreign_key('fk_horarios_actividad', 'horarios', 'actividades_grupales',
                          ['actividad_grupal_id'], ['id'], ondelete='CASCADE')
    op.drop_column('horarios', 'disciplina_id')


def downgrade():
    op.add_column('horarios', sa.Column('disciplina_id', sa.Integer(), nullable=False))
    op.drop_constraint('fk_horarios_actividad', 'horarios', type_='foreignkey')
    op.create_foreign_key('horarios_disciplina_id_fkey', 'horarios', 'disciplinas',
                          ['disciplina_id'], ['id'])
    op.drop_column('horarios', 'orden')
    op.drop_column('horarios', 'actividad_grupal_id')
