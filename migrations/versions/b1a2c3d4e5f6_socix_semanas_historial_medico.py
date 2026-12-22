"""socix, semanas, historial de rutinas y ficha medica

Revision ID: b1a2c3d4e5f6
Revises: fdb15b7463ee
Create Date: 2026-10-08

Resumen:
- Renombra la tabla ``miembros`` -> ``socix`` y ``miembro_actividades_grupales``
  -> ``socix_actividades_grupales``.
- Normaliza las claves foraneas a ``id_<entidad>``.
- Crea la tabla ``semanas`` (peso, series, repeticiones) y reemplaza las columnas
  de semana inline de ``rutina_ejercicios`` por 4 FK (``id_semana_1..4``).
- Agrega ``id_rutina`` y ``es_sosten`` a ``rutina_ejercicios``.
- Crea el historial ``socix_rutinas_historial``.
- Crea las tablas de ficha medica y las columnas medicas en ``socix``.
"""
from alembic import op
import sqlalchemy as sa

revision = 'b1a2c3d4e5f6'
down_revision = 'fdb15b7463ee'
branch_labels = None
depends_on = None


SEMANA_COLS = []
for _n in range(1, 5):
    SEMANA_COLS += [f'semana_{_n}_peso', f'semana_{_n}_series', f'semana_{_n}_rep']


def upgrade():
    bind = op.get_bind()

    # ---- 1. Renombres de tablas (antes de crear las FK a socix) ----------
    op.rename_table('miembros', 'socix')
    op.rename_table('miembro_actividades_grupales', 'socix_actividades_grupales')

    # ---- 2. Nuevas tablas -------------------------------------------------
    op.create_table(
        'semanas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('peso', sa.Numeric(6, 2), nullable=True),
        sa.Column('series', sa.Integer(), nullable=True),
        sa.Column('repeticiones', sa.String(length=50), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'condiciones_medicas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=150), nullable=False),
        sa.Column('categoria', sa.String(length=80), nullable=True),
        sa.Column('descripcion', sa.Text(), nullable=True),
        sa.Column('contraindicaciones', sa.Text(), nullable=True),
        sa.Column('activa', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('nombre'),
    )

    op.create_table(
        'socix_condiciones_medicas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('id_socix', sa.Integer(), nullable=False),
        sa.Column('id_condicion_medica', sa.Integer(), nullable=False),
        sa.Column('severidad', sa.String(length=20), nullable=True),
        sa.Column('fecha_diagnostico', sa.Date(), nullable=True),
        sa.Column('observaciones', sa.Text(), nullable=True),
        sa.Column('activa', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(['id_socix'], ['socix.id']),
        sa.ForeignKeyConstraint(['id_condicion_medica'], ['condiciones_medicas.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id_socix', 'id_condicion_medica', name='uq_socix_condicion'),
    )

    op.create_table(
        'socix_alergias',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('id_socix', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=80), nullable=True),
        sa.Column('descripcion', sa.Text(), nullable=False),
        sa.Column('reaccion', sa.Text(), nullable=True),
        sa.Column('activa', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(['id_socix'], ['socix.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'socix_medicamentos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('id_socix', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=150), nullable=False),
        sa.Column('dosis', sa.String(length=120), nullable=True),
        sa.Column('frecuencia', sa.String(length=120), nullable=True),
        sa.Column('motivo', sa.String(length=200), nullable=True),
        sa.Column('observaciones', sa.Text(), nullable=True),
        sa.Column('activa', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(['id_socix'], ['socix.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'socix_rutinas_historial',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('id_socix', sa.Integer(), nullable=False),
        sa.Column('id_rutina', sa.Integer(), nullable=False),
        sa.Column('fecha_registro', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['id_socix'], ['socix.id']),
        sa.ForeignKeyConstraint(['id_rutina'], ['rutinas.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id_socix', 'id_rutina', name='uq_socix_rutina_historial'),
    )

    # ---- 3. Columnas nuevas en rutina_ejercicios --------------------------
    op.add_column('rutina_ejercicios', sa.Column('id_rutina', sa.Integer(), nullable=True))
    op.add_column('rutina_ejercicios', sa.Column('es_sosten', sa.Boolean(), nullable=False, server_default=sa.false()))
    for n in range(1, 5):
        op.add_column('rutina_ejercicios', sa.Column(f'id_semana_{n}', sa.Integer(), nullable=True))

    # ---- 4. Poblar id_rutina y migrar semanas -----------------------------
    bind.execute(sa.text(
        'UPDATE rutina_ejercicios re SET id_rutina = rd.routine_id '
        'FROM rutina_dias rd WHERE re.routine_day_id = rd.id'
    ))

    filas = bind.execute(sa.text(
        'SELECT id, series, repeticiones, peso, '
        'semana_1_peso, semana_1_series, semana_1_rep, '
        'semana_2_peso, semana_2_series, semana_2_rep, '
        'semana_3_peso, semana_3_series, semana_3_rep, '
        'semana_4_peso, semana_4_series, semana_4_rep '
        'FROM rutina_ejercicios'
    )).mappings().all()

    for fila in filas:
        sets = {}
        for n in range(1, 5):
            peso = fila[f'semana_{n}_peso']
            series = fila[f'semana_{n}_series']
            rep = fila[f'semana_{n}_rep']
            if n == 1:
                peso = peso if peso is not None else fila['peso']
                series = series if series is not None else fila['series']
                rep = rep if rep is not None else fila['repeticiones']
            if peso is None and series is None and rep is None:
                continue
            sid = bind.execute(
                sa.text('INSERT INTO semanas (peso, series, repeticiones) '
                        'VALUES (:peso, :series, :rep) RETURNING id'),
                {'peso': peso, 'series': series, 'rep': rep},
            ).scalar()
            sets[f'id_semana_{n}'] = sid
        if sets:
            asignaciones = ', '.join(f'{col} = :{col}' for col in sets)
            bind.execute(sa.text(f'UPDATE rutina_ejercicios SET {asignaciones} WHERE id = :id'),
                         {**sets, 'id': fila['id']})

    # ---- 5. Renombrar columnas FK ----------------------------------------
    op.alter_column('usuarios', 'rol_id', new_column_name='id_rol')
    op.alter_column('usuarios', 'miembro_id', new_column_name='id_socix')
    op.alter_column('socix', 'plan_id', new_column_name='id_plan')
    op.alter_column('pagos', 'miembro_id', new_column_name='id_socix')
    op.alter_column('rutinas', 'miembro_id', new_column_name='id_socix')
    op.alter_column('rutinas', 'creada_por', new_column_name='id_usuario_creador')
    op.alter_column('rutina_dias', 'routine_id', new_column_name='id_rutina')
    op.alter_column('rutina_ejercicios', 'routine_day_id', new_column_name='id_rutina_dia')
    op.alter_column('rutina_ejercicios', 'exercise_id', new_column_name='id_ejercicio')
    op.alter_column('socix_actividades_grupales', 'miembro_id', new_column_name='id_socix')
    op.alter_column('socix_actividades_grupales', 'actividad_grupal_id', new_column_name='id_actividad_grupal')
    op.alter_column('recordatorios_vencimiento', 'miembro_id', new_column_name='id_socix')
    op.alter_column('horarios', 'actividad_grupal_id', new_column_name='id_actividad_grupal')

    # ---- 6. FKs y nulabilidad en rutina_ejercicios ------------------------
    op.alter_column('rutina_ejercicios', 'id_rutina_dia', nullable=True)
    op.alter_column('rutina_ejercicios', 'id_rutina', nullable=False)
    op.create_foreign_key('fk_rutina_ejercicios_rutinas', 'rutina_ejercicios', 'rutinas',
                          ['id_rutina'], ['id'])
    for n in range(1, 5):
        op.create_foreign_key(f'fk_rutina_ejercicios_semana_{n}', 'rutina_ejercicios', 'semanas',
                              [f'id_semana_{n}'], ['id'])

    # ---- 7. Eliminar columnas de semana inline y base ---------------------
    for col in SEMANA_COLS + ['series', 'repeticiones', 'peso']:
        op.drop_column('rutina_ejercicios', col)

    # ---- 7b. Renombrar constraints unique que cambiaron de nombre --------
    op.execute('ALTER TABLE recordatorios_vencimiento '
               'RENAME CONSTRAINT uq_rec_venc_miembro_anio_mes TO uq_rec_venc_socix_anio_mes')
    op.execute('ALTER TABLE rutina_dias '
               'RENAME CONSTRAINT uq_rutina_dias_routine_numero TO uq_rutina_dias_rutina_numero')

    # ---- 8. Columnas de ficha medica en socix ----------------------------
    op.add_column('socix', sa.Column('apto_fisico', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('socix', sa.Column('fecha_apto_fisico', sa.Date(), nullable=True))
    op.add_column('socix', sa.Column('observaciones_medicas', sa.Text(), nullable=True))
    op.add_column('socix', sa.Column('contacto_emergencia_nombre', sa.String(length=150), nullable=True))
    op.add_column('socix', sa.Column('contacto_emergencia_telefono', sa.String(length=50), nullable=True))


def downgrade():
    op.execute('ALTER TABLE rutina_dias '
               'RENAME CONSTRAINT uq_rutina_dias_rutina_numero TO uq_rutina_dias_routine_numero')
    op.execute('ALTER TABLE recordatorios_vencimiento '
               'RENAME CONSTRAINT uq_rec_venc_socix_anio_mes TO uq_rec_venc_miembro_anio_mes')

    # ---- Columnas medicas ----
    for col in ('contacto_emergencia_telefono', 'contacto_emergencia_nombre',
                'observaciones_medicas', 'fecha_apto_fisico', 'apto_fisico'):
        op.drop_column('socix', col)

    # ---- Columnas base y de semana ----
    op.add_column('rutina_ejercicios', sa.Column('series', sa.String(length=50), nullable=True))
    op.add_column('rutina_ejercicios', sa.Column('repeticiones', sa.String(length=50), nullable=True))
    op.add_column('rutina_ejercicios', sa.Column('peso', sa.Numeric(6, 2), nullable=True))
    for n in range(1, 5):
        op.add_column('rutina_ejercicios', sa.Column(f'semana_{n}_peso', sa.Numeric(6, 2), nullable=True))
        op.add_column('rutina_ejercicios', sa.Column(f'semana_{n}_series', sa.Integer(), nullable=True))
        op.add_column('rutina_ejercicios', sa.Column(f'semana_{n}_rep', sa.String(length=50), nullable=True))

    bind = op.get_bind()
    filas = bind.execute(sa.text(
        'SELECT id, id_semana_1, id_semana_2, id_semana_3, id_semana_4 FROM rutina_ejercicios'
    )).mappings().all()
    for fila in filas:
        for n in range(1, 5):
            sid = fila[f'id_semana_{n}']
            if not sid:
                continue
            sem = bind.execute(sa.text('SELECT peso, series, repeticiones FROM semanas WHERE id = :id'),
                               {'id': sid}).mappings().first()
            if not sem:
                continue
            bind.execute(sa.text(
                f'UPDATE rutina_ejercicios SET semana_{n}_peso = :peso, '
                f'semana_{n}_series = :series, semana_{n}_rep = :rep WHERE id = :id'),
                {'peso': sem['peso'], 'series': sem['series'], 'rep': sem['repeticiones'], 'id': fila['id']})
            if n == 1:
                bind.execute(sa.text(
                    'UPDATE rutina_ejercicios SET peso = :peso, series = :series, '
                    'repeticiones = :rep WHERE id = :id'),
                    {'peso': sem['peso'], 'series': sem['series'], 'rep': sem['repeticiones'], 'id': fila['id']})

    for n in range(1, 5):
        op.drop_constraint(f'fk_rutina_ejercicios_semana_{n}', 'rutina_ejercicios', type_='foreignkey')
    op.drop_constraint('fk_rutina_ejercicios_rutinas', 'rutina_ejercicios', type_='foreignkey')
    op.alter_column('rutina_ejercicios', 'id_rutina_dia', nullable=False)
    op.drop_column('rutina_ejercicios', 'id_rutina')
    op.drop_column('rutina_ejercicios', 'es_sosten')
    for n in range(1, 5):
        op.drop_column('rutina_ejercicios', f'id_semana_{n}')

    # ---- Renombres FK inversos ----
    op.alter_column('horarios', 'id_actividad_grupal', new_column_name='actividad_grupal_id')
    op.alter_column('recordatorios_vencimiento', 'id_socix', new_column_name='miembro_id')
    op.alter_column('socix_actividades_grupales', 'id_actividad_grupal', new_column_name='actividad_grupal_id')
    op.alter_column('socix_actividades_grupales', 'id_socix', new_column_name='miembro_id')
    op.alter_column('rutina_ejercicios', 'id_ejercicio', new_column_name='exercise_id')
    op.alter_column('rutina_ejercicios', 'id_rutina_dia', new_column_name='routine_day_id')
    op.alter_column('rutina_dias', 'id_rutina', new_column_name='routine_id')
    op.alter_column('rutinas', 'id_usuario_creador', new_column_name='creada_por')
    op.alter_column('rutinas', 'id_socix', new_column_name='miembro_id')
    op.alter_column('pagos', 'id_socix', new_column_name='miembro_id')
    op.alter_column('socix', 'id_plan', new_column_name='plan_id')
    op.alter_column('usuarios', 'id_socix', new_column_name='miembro_id')
    op.alter_column('usuarios', 'id_rol', new_column_name='rol_id')

    # ---- Tablas inversas ----
    op.rename_table('socix_actividades_grupales', 'miembro_actividades_grupales')
    op.rename_table('socix', 'miembros')

    op.drop_table('socix_rutinas_historial')
    op.drop_table('socix_medicamentos')
    op.drop_table('socix_alergias')
    op.drop_table('socix_condiciones_medicas')
    op.drop_table('condiciones_medicas')
    op.drop_table('semanas')
