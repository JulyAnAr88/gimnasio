"""plan_familiar_y_rol_entrenador

Inserta (si no existen) el Plan Familiar y el rol entrenador en bases existentes.

Revision ID: a1b2c3d4e5f6
Revises: 6d9cb72042a8
Create Date: 2026-10-12 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '6d9cb72042a8'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()

    # Rol entrenador (acceso a todo backoffice excepto finanzas)
    if not conn.execute(sa.text("SELECT 1 FROM roles WHERE nombre = 'entrenador'")).first():
        conn.execute(sa.text(
            "INSERT INTO roles (nombre, descripcion) "
            "VALUES ('entrenador', 'Entrenador: acceso a todo excepto finanzas')"
        ))

    # Plan Familiar (producto: responsable de pago, descuento 3000 por miembro)
    if not conn.execute(sa.text(
            "SELECT 1 FROM planes WHERE tipo_plan = 'familiar'")).first():
        planes = sa.table(
            'planes',
            sa.column('nombre', sa.String),
            sa.column('tipo_plan', sa.String),
            sa.column('dias_rutina', sa.Integer),
            sa.column('permite_mezclar', sa.Boolean),
            sa.column('orientacion', sa.String),
            sa.column('precio', sa.Numeric),
            sa.column('duracion_dias', sa.Integer),
            sa.column('descuento_familiar', sa.Numeric),
            sa.column('descripcion', sa.Text),
            sa.column('activo', sa.Boolean),
        )
        conn.execute(planes.insert().values(
            nombre='Plan Familiar',
            tipo_plan='familiar',
            dias_rutina=0,
            permite_mezclar=True,
            orientacion='mixto',
            precio=0,
            duracion_dias=30,
            descuento_familiar=3000,
            descripcion=('Plan familiar: mínimo 3 socios, un responsable de pago. '
                         'Descuento de $3000 por miembro sobre el plan de cada uno.'),
            activo=True,
        ))


def downgrade():
    conn = op.get_bind()
    conn.execute(sa.text(
        "DELETE FROM planes WHERE tipo_plan = 'familiar' AND precio = 0"))
    conn.execute(sa.text("DELETE FROM roles WHERE nombre = 'entrenador'"))
