from datetime import date, datetime
from decimal import Decimal

from app.extensions import db
from app.models import (
    CondicionMedica,
    Ejercicio,
    Entrenador,
    Miembro,
    Plan,
    Rol,
    Rutina,
    RutinaDia,
    RutinaEjercicio,
    Semana,
    SocixCondicionMedica,
    Usuario,
)

ROLES = [
    ('admin', 'Administrador del sistema'),
    ('entrenador', 'Entrenador: acceso a todo excepto finanzas'),
    ('usuario', 'Socio / usuario final'),
]

EJERCICIOS = [
    ('Trote en cinta', 'Cardio', 'Precalentamiento', 'Entrada en calor general', '5-10 min a ritmo suave', True),
    ('Bicicleta fija', 'Cardio', 'Precalentamiento', 'Entrada en calor', '5-10 min', True),
    ('Movilidad articular', 'General', 'Precalentamiento', 'Movilidad de articulaciones', '8-10 repeticiones', True),
    ('Prensa de piernas', 'Piernas', 'Musculación', 'Trabajo de cuádriceps y glúteos', 'Pies al ancho de hombros', False),
    ('Sentadilla libre', 'Piernas', 'Musculación', 'Trabajo completo de tren inferior', 'Espalda recta, profundidad 90°', False),
    ('Peso muerto', 'Espalda baja / Isquios', 'Musculación', 'Patrón de bisagra', 'Mantener espalda neutra', False),
    ('Press de banca', 'Pecho', 'Musculación', 'Empuje horizontal', 'Codos a 45°', False),
    ('Press militar', 'Hombros', 'Musculación', 'Empuje vertical', 'No arquear lumbar', False),
    ('Remo con barra', 'Espalda', 'Musculación', 'Tracción horizontal', 'Torso firme', False),
    ('Dominadas', 'Espalda', 'Musculación', 'Tracción vertical', 'Control excéntrico', False),
    ('Curl bíceps', 'Bíceps', 'Musculación', 'Aislamiento de bíceps', 'Sin balanceo', False),
    ('Extensión de tríceps', 'Tríceps', 'Musculación', 'Aislamiento de tríceps', 'Codos fijos', False),
    ('Plancha abdominal', 'Core', 'Funcional', 'Estabilidad de core', 'Mantener 30-60s', False),
    ('Abdominales', 'Core', 'Musculación', 'Flexión de tronco', 'Movimiento controlado', False),
]


# Catálogo orientativo basado en el cuestionario PAR-Q+ (cribado pre-actividad).
CONDICIONES_MEDICAS = [
    ('Cardiovascular', 'Enfermedad cardiovascular / cardíaca', 'Requiere apto médico y control de intensidad.'),
    ('Cardiovascular', 'Hipertensión arterial', 'Evitar esfuerzos isométricos máximos y Valsalva.'),
    ('Cardiovascular', 'Arritmia cardíaca', 'Ajustar intensidad según indicación médica.'),
    ('Cardiovascular', 'Insuficiencia cardíaca', 'Trabajo aeróbico de baja intensidad y progresión lenta.'),
    ('Cardiovascular', 'Accidente cerebrovascular (ACV)', 'Trabajo supervisado y progresivo.'),
    ('Metabólica', 'Diabetes tipo 1', 'Control glucémico; atención a hipoglucemias.'),
    ('Metabólica', 'Diabetes tipo 2', 'Control glucémico; progresión gradual.'),
    ('Metabólica', 'Prediabetes', 'Priorizar trabajo aeróbico y de fuerza progresiva.'),
    ('Metabólica', 'Dislipemia (colesterol alto)', 'Combinar aeróbico y fuerza.'),
    ('Metabólica', 'Obesidad', 'Cuidar impacto articular; cargas progresivas.'),
    ('Metabólica', 'Trastornos tiroideos', 'Ajustar según respuesta al esfuerzo.'),
    ('Metabólica', 'Enfermedad renal crónica', 'Evitar deshidratación y sobrecarga.'),
    ('Respiratoria', 'Asma', 'Calentamiento prolongado; atención a la disnea.'),
    ('Respiratoria', 'EPOC', 'Ejercicio aeróbico dosificado y supervisado.'),
    ('Respiratoria', 'Apnea del sueño', 'Progresar de a poco; monitorear fatiga.'),
    ('Osteoarticular', 'Artritis', 'Evitar impactos; priorizar movilidad y fuerza suave.'),
    ('Osteoarticular', 'Artrosis', 'Rango de movimiento tolerable; sin impacto.'),
    ('Osteoarticular', 'Osteoporosis', 'Evitar flexión de columna con carga y giros bruscos.'),
    ('Osteoarticular', 'Problemas de espalda / columna', 'Cuidar técnica; evitar cargas axiales altas.'),
    ('Osteoarticular', 'Lesión articular', 'Adaptar ejercicios según la articulación afectada.'),
    ('Osteoarticular', 'Prótesis de cadera o rodilla', 'Respetar rangos y evitar impactos.'),
    ('Oncológica', 'Cáncer (en tratamiento)', 'Requiere autorización médica; intensidad adaptada.'),
    ('Oncológica', 'Cáncer (en remisión)', 'Progresión gradual y supervisada.'),
    ('Salud mental', 'Depresión', 'Actividad regular; progresión flexible.'),
    ('Salud mental', 'Ansiedad', 'Trabajo aeróbico y respiratorio.'),
    ('Salud mental', 'Trastorno de la conducta alimentaria', 'Acompañamiento profesional; evitar enfoque en peso.'),
    ('Neurológica', 'Epilepsia', 'Evitar esfuerzos extremos y deshidratación.'),
    ('Neurológica', 'Lesión medular', 'Programa adaptado y supervisado.'),
    ('Neurológica', 'Esclerosis múltiple', 'Evitar sobrecalentamiento; dosificar.'),
    ('Neurológica', 'Enfermedad de Parkinson', 'Trabajo de equilibrio y coordinación.'),
    ('Otras', 'Embarazo / posparto', 'Adaptar según trimestre y autorización médica.'),
    ('Otras', 'Cirugía reciente', 'Respetar tiempos de recuperación.'),
    ('Otras', 'Vértigo / mareos', 'Trabajo con apoyo y control postural.'),
    ('Otras', 'Tendinopatía', 'Carga progresiva y excéntricos controlados.'),
]

ENTRENADORES = [
    ('Mariano', 'Pereyra', '30111222', 'Musculación', 'mariano@corpo.gym'),
    ('Lucía', 'Gómez', '32444555', 'Funcional', 'lucia@corpo.gym'),
    ('Sofía', 'Ramírez', '33999888', 'Spinning', 'sofia@corpo.gym'),
]

# Socios de prueba: combinaciones de plan, estado de rutina e histórico.
# (dni, nombre, apellido, plan, rutina, telefono, direccion, fecha_nacimiento, ficha_ok, historicas)
SOCIOS_EJEMPLO = [
    ('41111111', 'Camila', 'Ferreyra', 'Plan 2 días', 'completa',
     '11 5555-1111', 'Av. Siempreviva 100', date(1994, 3, 12), True, 2),
    ('42222222', 'Tomás', 'Quiroga', 'Plan 2 días', 'en_proceso',
     '11 5555-2222', 'Calle Falsa 123', date(1988, 7, 2), True, 1),
    ('43333333', 'Bruno', 'Sosa', 'Plan 3 días', 'completa',
     '11 5555-3333', 'Ruta 8 km 30', date(1975, 6, 18), False, 1),
    ('44444444', 'Lucía', 'Benítez', 'Plan 3 días', 'en_proceso',
     '11 5555-4444', 'Los Andes 45', date(1999, 1, 30), True, 0),
    ('45555555', 'Ezequiel', 'Molina', 'Plan Completo', 'sin_rutina',
     None, None, None, False, 0),
    ('46666666', 'Micaela', 'Ortiz', 'Plan Completo', 'asignada',
     '11 5555-6666', 'San Martín 780', date(2001, 11, 25), True, 0),
]

SEMANAS_BASE = [(Decimal('20'), 3, '10'), (Decimal('25'), 3, '10'),
                (Decimal('30'), 3, '8'), (Decimal('32.5'), 4, '8')]

EC_SEED = ('Trote en cinta', 'Bicicleta fija', 'Movilidad articular')
SOSTEN_SEED = ('Plancha abdominal', 'Abdominales', 'Curl bíceps')


def seed():
    for nombre, desc in ROLES:
        if not Rol.query.filter_by(nombre=nombre).first():
            db.session.add(Rol(nombre=nombre, descripcion=desc))
    db.session.commit()

    for nombre, grupo, cat, desc, instr, ec in EJERCICIOS:
        if not Ejercicio.query.filter_by(nombre=nombre).first():
            db.session.add(Ejercicio(
                nombre=nombre, grupo_muscular=grupo, categoria=cat,
                descripcion=desc, instrucciones=instr, es_precalentamiento=ec,
            ))

    if not Plan.query.filter_by(nombre='Plan Completo').first():
        db.session.add(Plan(
            nombre='Plan Completo', tipo_plan='completo', dias_rutina=4,
            permite_mezclar=True, orientacion='mixto', precio=25000,
            duracion_dias=30, descripcion='Rutina + actividades grupales',
        ))
    if not Plan.query.filter_by(nombre='Plan 3 días').first():
        db.session.add(Plan(
            nombre='Plan 3 días', tipo_plan='3_dias', dias_rutina=3,
            permite_mezclar=False, orientacion='rutina', precio=18000,
            duracion_dias=30, descripcion='Solo rutina o solo actividades grupales',
        ))
    if not Plan.query.filter_by(nombre='Plan 2 días').first():
        db.session.add(Plan(
            nombre='Plan 2 días', tipo_plan='2_dias', dias_rutina=2,
            permite_mezclar=False, orientacion='rutina', precio=14000,
            duracion_dias=30, descripcion='Solo rutina o solo actividades grupales',
        ))
    if not Plan.query.filter_by(nombre='Plan Familiar').first():
        db.session.add(Plan(
            nombre='Plan Familiar', tipo_plan='familiar', dias_rutina=0,
            permite_mezclar=True, orientacion='mixto', precio=0,
            duracion_dias=30,
            descuento_familiar=3000,
            descripcion='Plan familiar: mínimo 3 socios, un responsable de pago. '
                        'Descuento de $3000 por miembro sobre el plan de cada uno.',
        ))
    for nombre, apellido, dni, especialidad, email in ENTRENADORES:
        if not Entrenador.query.filter_by(dni=dni).first():
            db.session.add(Entrenador(
                nombre=nombre, apellido=apellido, dni=dni,
                especialidad=especialidad, email=email, activo=True,
            ))
    for categoria, nombre, contraindicaciones in CONDICIONES_MEDICAS:
        if not CondicionMedica.query.filter_by(nombre=nombre).first():
            db.session.add(CondicionMedica(
                nombre=nombre, categoria=categoria, contraindicaciones=contraindicaciones, activa=True,
            ))
    db.session.commit()

    rol_admin = Rol.query.filter_by(nombre='admin').first()
    if not Usuario.query.filter_by(email='admin@corpo.gym').first():
        admin = Usuario(email='admin@corpo.gym', username='admin', id_rol=rol_admin.id, activo=True)
        admin.set_password('admin1234')
        db.session.add(admin)
        db.session.commit()
        print('Admin creado: admin@corpo.gym / admin1234')

    _seed_socios_ejemplo()


def _crear_rutina_ejemplo(miembro, dias, mes, numero, estado_rutina, activa, fecha_creacion=None):
    """Arma una rutina de ejemplo con EC, días, Sostén y sus 4 semanas."""
    rutina = Rutina(
        id_socix=miembro.id, mes=mes, numero=numero, dias_totales=dias,
        tipo='rutina_principal', objetivo='Rutina de ejemplo',
        activa=activa, es_template=False, estado='asignada',
    )
    if fecha_creacion is not None:
        rutina.fecha_creacion = fecha_creacion
    db.session.add(rutina)
    db.session.flush()

    for i, nombre in enumerate(EC_SEED, start=1):
        ejercicio = Ejercicio.query.filter_by(nombre=nombre).first()
        if not ejercicio:
            continue
        re = RutinaEjercicio(id_rutina=rutina.id, id_rutina_dia=None,
                             id_ejercicio=ejercicio.id, orden=i,
                             es_precalentamiento=True, descanso='30s')
        re.semana_1 = Semana(peso=Decimal('0'), series=2, repeticiones='15', completada=False)
        db.session.add(re)

    for i, nombre in enumerate(SOSTEN_SEED, start=1):
        ejercicio = Ejercicio.query.filter_by(nombre=nombre).first()
        if not ejercicio:
            continue
        re = RutinaEjercicio(id_rutina=rutina.id, id_rutina_dia=None,
                             id_ejercicio=ejercicio.id, orden=i, es_sosten=True,
                             descanso='45s')
        re.semana_1 = Semana(peso=Decimal('0'), series=3, repeticiones='15', completada=False)
        db.session.add(re)

    ejercicios_dia = [e for e in Ejercicio.query.filter_by(activo=True).all()
                      if not e.es_precalentamiento]
    for n in range(1, dias + 1):
        dia = RutinaDia(id_rutina=rutina.id, numero_dia=n, nombre_dia=f'Día {n}', orden=n)
        db.session.add(dia)
        db.session.flush()
        for j in range(2):
            ejercicio = ejercicios_dia[(n + j - 1) % len(ejercicios_dia)]
            re = RutinaEjercicio(id_rutina=rutina.id, id_rutina_dia=dia.id,
                                 id_ejercicio=ejercicio.id, orden=j + 1, descanso='60s')
            db.session.add(re)
            db.session.flush()
            for w in range(1, 5):
                if estado_rutina == 'asignada' and w > 1:
                    continue
                if estado_rutina == 'en_proceso' and w == 4:
                    continue
                if estado_rutina == 'completa':
                    completada = True
                elif estado_rutina == 'en_proceso':
                    completada = w <= 2
                else:
                    completada = False
                peso, series, repeticiones = SEMANAS_BASE[w - 1]
                sem = Semana(peso=peso, series=series, repeticiones=repeticiones,
                             completada=completada)
                setattr(re, f'semana_{w}', sem)
    rutina.recalcular_estado()
    return rutina


def _semilla_rutina(miembro, estado, historicas=0):
    """Rutinas de ejemplo: 'historicas' completadas + la actual (la última queda activa).

    Clave de negocio (mes, número): los históricos van en meses anteriores con
    número 1..n y la actual en el mes corriente con el número siguiente.
    """
    if Rutina.query.filter_by(id_socix=miembro.id, es_template=False).first():
        return
    total = historicas + (0 if estado == 'sin_rutina' else 1)
    if total == 0:
        return
    dias = miembro.plan.dias_rutina if miembro.plan else 3
    hoy = date.today()
    for j in range(1, total + 1):
        es_actual = j == total
        offset = total - j
        anio, mes = hoy.year, hoy.month - offset
        if mes < 1:
            mes += 12
            anio -= 1
        if es_actual:
            rutina = _crear_rutina_ejemplo(miembro, dias, mes, j, estado, activa=True)
        else:
            creada = datetime(anio, mes, 15, 10, 0)
            rutina = _crear_rutina_ejemplo(miembro, dias, mes, j, 'completa', activa=False,
                                           fecha_creacion=creada)
            rutina.fecha_completada = datetime(anio, mes, 27, 18, 0)
    db.session.commit()


def _seed_socios_ejemplo():
    hoy = date.today()
    for (dni, nombre, apellido, plan_nombre, estado, tel, direccion, fnac,
         ficha_ok, historicas) in SOCIOS_EJEMPLO:
        miembro = Miembro.query.filter_by(dni=dni).first()
        if miembro is None:
            plan = Plan.query.filter_by(nombre=plan_nombre).first()
            miembro = Miembro(
                dni=dni, nombre=nombre, apellido=apellido,
                nombre_mostrar=f'{nombre} {apellido}',
                id_plan=plan.id if plan else None,
                estado_membresia='activa', estado='activo',
                fecha_inicio=hoy, telefono=tel, direccion=direccion, fecha_nacimiento=fnac,
                apto_fisico=ficha_ok, fecha_apto_fisico=hoy if ficha_ok else None,
                ficha_medica_completa=ficha_ok,
                fecha_ficha_medica=datetime.utcnow() if ficha_ok else None,
            )
            db.session.add(miembro)
            db.session.flush()
            if ficha_ok and not miembro.condiciones:
                cond = CondicionMedica.query.filter_by(nombre='Hipertensión arterial').first()
                if cond:
                    miembro.condiciones.append(
                        SocixCondicionMedica(id_condicion_medica=cond.id, activa=True))
        # Idempotente: solo crea rutinas si el socio todavía no tiene ninguna.
        _semilla_rutina(miembro, estado, historicas)
    db.session.commit()
