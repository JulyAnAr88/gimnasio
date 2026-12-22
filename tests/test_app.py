def test_login_admin(admin_client):
    r = admin_client.get('/admin/dashboard')
    assert r.status_code == 200


def test_login_incorrecto(client):
    r = client.post('/auth/login', data={'email': 'admin@test.com', 'password': 'mala'})
    assert r.status_code == 200
    assert b'incorrectas' in r.data.lower() or b'incorrect' in r.data.lower()


def test_acceso_admin_restringido_a_anonimo(client):
    r = client.get('/admin/dashboard')
    assert r.status_code in (302, 401)


def test_crear_ejercicio(admin_client):
    r = admin_client.post('/ejercicios/nuevo', data={
        'nombre': 'Remo', 'grupo_muscular': 'Espalda'
    }, follow_redirects=True)
    assert r.status_code == 200
    assert b'Remo' in r.data


def test_dashboard_con_recordatorios(admin_client):
    r = admin_client.get('/admin/dashboard')
    assert r.status_code == 200
    assert b'Recordatorios' in r.data


def test_export_pdf_admin(admin_client, app):
    from app.models import Ejercicio, Rutina, RutinaDia, RutinaEjercicio, Semana
    with app.app_context():
        exs = Ejercicio.query.all()
        r = Rutina(nombre='R', dias_totales=1, tipo='rutina_principal')
        from app.extensions import db
        db.session.add(r)
        db.session.flush()
        dia = RutinaDia(id_rutina=r.id, numero_dia=1)
        db.session.add(dia)
        db.session.flush()
        re = RutinaEjercicio(id_rutina=r.id, id_rutina_dia=dia.id, id_ejercicio=exs[0].id, orden=1)
        re.semana_1 = Semana(series=3, repeticiones='10')
        db.session.add(re)
        db.session.commit()
        rid = r.id
    resp = admin_client.get(f'/rutinas/{rid}/export/admin')
    assert resp.status_code == 200
    assert resp.data[:5] == b'%PDF-'


def test_recordatorios_idempotente(app):
    from datetime import date

    from app.extensions import db
    from app.models import Miembro, Plan
    from app.scheduler.jobs import generar_recordatorios_vencimiento
    with app.app_context():
        plan = Plan.query.first()
        m = Miembro(nombre='A', apellido='B', dni='1', id_plan=plan.id,
                    estado_membresia='activa',
                    fecha_vencimiento_membresia=date(2026, 10, 10))
        db.session.add(m)
        db.session.commit()
        assert generar_recordatorios_vencimiento(10, 10) == 1
        assert generar_recordatorios_vencimiento(10, 10) == 0


def test_crear_actividad_con_horarios(admin_client, app):
    import json

    form = admin_client.get('/actividades/nueva')
    assert form.status_code == 200
    assert 'Agregar día'.encode() in form.data

    horarios = [
        {'dia': 'Lunes', 'clases': [
            {'inicio': '10:00', 'fin': '11:30'},
            {'inicio': '14:00', 'fin': '15:30'},
        ]},
        {'dia': 'Miércoles', 'clases': [{'inicio': '09:00', 'fin': '10:00'}]},
    ]
    r = admin_client.post('/actividades/nueva', data={
        'nombre': 'Funcional',
        'disciplina': 'Cross',
        'horarios_json': json.dumps(horarios),
    }, follow_redirects=True)
    assert r.status_code == 200
    assert b'Funcional' in r.data

    from app.models import ActividadGrupal
    with app.app_context():
        a = ActividadGrupal.query.filter_by(nombre='Funcional').first()
        assert a is not None
        assert len(a.horarios) == 3
        assert a.horarios[0].dia_semana == 'Lunes'
        assert a.horarios_resumen() == 'Lunes: 10:00-11:30, 14:00-15:30; Miércoles: 09:00-10:00'


def test_crear_socio_desde_admin(admin_client, app):
    r = admin_client.post('/admin/miembros/nuevo', data={
        'nombre': 'Juan', 'apellido': 'Pérez', 'dni': '30111222',
        'estado_membresia': 'activa',
    }, follow_redirects=True)
    assert r.status_code == 200
    assert b'Juan' in r.data

    from app.models import Miembro
    with app.app_context():
        assert Miembro.query.filter_by(dni='30111222').first() is not None


def test_crear_plan(admin_client, app):
    r = admin_client.post('/admin/planes/nuevo', data={
        'nombre': 'Plan Test', 'tipo_plan': '2_dias', 'dias_rutina': '2',
        'precio': '1500', 'duracion_dias': '30', 'orientacion': 'rutina', 'activo': 'on',
    }, follow_redirects=True)
    assert r.status_code == 200
    from app.models import Plan
    with app.app_context():
        p = Plan.query.filter_by(nombre='Plan Test').first()
        assert p is not None
        assert p.permite_mezclar is False
        assert p.orientacion == 'rutina'


def test_plan_completo_permite_mezclar(admin_client, app):
    admin_client.post('/admin/planes/nuevo', data={
        'nombre': 'Plan Full', 'tipo_plan': 'completo', 'dias_rutina': '4',
        'precio': '2500', 'duracion_dias': '30', 'activo': 'on',
    }, follow_redirects=True)
    from app.models import Plan
    with app.app_context():
        p = Plan.query.filter_by(nombre='Plan Full').first()
        assert p is not None
        assert p.permite_mezclar is True
        assert p.orientacion == 'mixto'


def test_crear_socio_con_acceso(admin_client, app):
    r = admin_client.post('/admin/miembros/nuevo', data={
        'nombre': 'Ana', 'apellido': 'Lopez', 'dni': '30999888',
        'email': 'ana@test.com', 'estado_membresia': 'activa', 'crear_acceso': 'on',
    }, follow_redirects=True)
    assert r.status_code == 200
    from app.models import Usuario
    with app.app_context():
        u = Usuario.query.filter_by(email='ana@test.com').first()
        assert u is not None
        assert u.debe_cambiar_password is True


def test_cambio_password_obligatorio(app):
    from app.extensions import db
    from app.models import Rol, Usuario
    with app.app_context():
        rol = Rol.query.filter_by(nombre='usuario').first()
        u = Usuario(email='nuevo@test.com', username='nuevo', id_rol=rol.id,
                    activo=True, debe_cambiar_password=True)
        u.set_password('temp1234')
        db.session.add(u)
        db.session.commit()
    client = app.test_client()
    r = client.post('/auth/login', data={'email': 'nuevo@test.com', 'password': 'temp1234'})
    assert r.status_code == 302
    assert '/auth/cambiar-password' in r.headers['Location']
    r = client.get('/admin/dashboard')
    assert r.status_code == 302
    assert '/auth/cambiar-password' in r.headers['Location']
    r = client.post('/auth/cambiar-password', data={
        'password_actual': 'temp1234', 'password_nueva': 'nuevaclave123',
        'password_confirmar': 'nuevaclave123',
    }, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        u = Usuario.query.filter_by(email='nuevo@test.com').first()
        assert u.debe_cambiar_password is False


def test_crud_entrenador(admin_client, app):
    r = admin_client.post('/admin/entrenadores/nuevo', data={
        'nombre': 'Ana', 'apellido': 'Gomez', 'dni': '30101010',
        'especialidad': 'Zumba', 'activo': 'on',
    }, follow_redirects=True)
    assert r.status_code == 200
    assert b'Gomez' in r.data

    from app.models import Entrenador
    with app.app_context():
        e = Entrenador.query.filter_by(dni='30101010').first()
        assert e is not None
        assert e.especialidad == 'Zumba'
        eid = e.id

    r = admin_client.post(f'/admin/entrenadores/{eid}/eliminar', follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        assert Entrenador.query.filter_by(id=eid).first() is None


def _crear_plantilla(app):
    from app.extensions import db
    from app.models import Ejercicio, Rutina, RutinaDia, RutinaEjercicio, Semana
    with app.app_context():
        ex = Ejercicio.query.first()
        r = Rutina(nombre='Full body', dias_totales=1, tipo='rutina_principal', es_template=True)
        db.session.add(r)
        db.session.flush()
        d = RutinaDia(id_rutina=r.id, numero_dia=1)
        db.session.add(d)
        db.session.flush()
        re = RutinaEjercicio(id_rutina=r.id, id_rutina_dia=d.id, id_ejercicio=ex.id, orden=1)
        re.semana_1 = Semana(series=3, repeticiones='10')
        db.session.add(re)
        db.session.commit()
        return r.id, re.id


def test_asignar_y_completar_rutina(admin_client, app):
    from app.extensions import db
    from app.models import Miembro, Plan, Rol, Rutina, Usuario

    plantilla_id, _ = _crear_plantilla(app)
    with app.app_context():
        plan = Plan.query.first()
        m = Miembro(nombre='Luis', apellido='Diaz', dni='30404040', id_plan=plan.id,
                    estado_membresia='activa')
        db.session.add(m)
        db.session.commit()
        mid = m.id
        rol = Rol.query.filter_by(nombre='usuario').first()
        u = Usuario(email='luis@test.com', username='luis', id_rol=rol.id,
                    id_socix=mid, activo=True)
        u.set_password('luis1234')
        db.session.add(u)
        db.session.commit()

    r = admin_client.post(f'/admin/miembros/{mid}/rutinas/asignar',
                          data={'template_id': str(plantilla_id)}, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        rut = Rutina.query.filter_by(id_socix=mid, es_template=False).first()
        assert rut is not None
        assert rut.estado == 'asignada'
        assert rut.progreso() == 0
        rid = rut.id
        re_ids = [re.id for d in rut.dias for re in d.ejercicios]

    client = admin_client
    client.get('/auth/logout')
    login = client.post('/auth/login', data={'email': 'luis@test.com', 'password': 'luis1234'})
    # Primer login obliga a completar ficha médica
    assert login.headers.get('Location') in ('/usuario/dashboard', '/usuario/ficha-medica'), (login.status_code, login.headers.get('Location'))
    resp = client.get('/usuario/ficha-medica')
    assert resp.status_code == 200
    # Completar ficha médica
    import re
    html = resp.get_data(as_text=True)
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)
    r = client.post('/usuario/ficha-medica', data={'csrf_token': token}, follow_redirects=True)
    assert r.status_code == 200
    for url in ['/usuario/dashboard', '/usuario/mis-rutinas', '/usuario/tabata',
                '/usuario/actividades', f'/usuario/rutina/{rid}/completar']:
        resp = client.get(url)
        assert resp.status_code == 200, (url, resp.status_code, resp.headers.get('Location'))

    data = {}
    for re_id in re_ids:
        for n in range(1, 5):
            data[f'semana_{n}_peso_{re_id}'] = '20'
            data[f'semana_{n}_series_{re_id}'] = '4'
            data[f'semana_{n}_rep_{re_id}'] = '10'
    # Cargar valores sin tildar los checks no termina la rutina
    r = client.post(f'/usuario/rutina/{rid}/completar', data=data, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        rut = Rutina.query.get(rid)
        assert rut.estado == 'asignada'
        assert rut.progreso() == 0

    # Con todos los checks tildados la rutina queda completa
    for re_id in re_ids:
        for n in range(1, 5):
            data[f'completada_{n}_{re_id}'] = 'on'
    r = client.post(f'/usuario/rutina/{rid}/completar', data=data, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        rut = Rutina.query.filter_by(id=rid).first()
        assert rut.estado == 'completa'
        assert rut.progreso() == 100
        assert rut.fecha_completada is not None
        from app.models import SocixRutinaHistorial
        assert SocixRutinaHistorial.query.filter_by(id_socix=mid, id_rutina=rid).first() is not None

    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'admin@test.com', 'password': 'admin1234'})
    r = client.get('/admin/dashboard')
    assert r.status_code == 200
    assert b'Luis' in r.data


def test_ficha_medica_socio(admin_client, app):
    import re

    from app.extensions import db
    from app.models import CondicionMedica, Miembro, Rol, SocixCondicionMedica, Usuario
    with app.app_context():
        cond = CondicionMedica(nombre='Hipertensión arterial', categoria='Cardiovascular')
        db.session.add(cond)
        db.session.commit()
        cond_id = cond.id

    admin_client.post('/admin/miembros/nuevo', data={
        'nombre': 'Mario', 'apellido': 'Salud', 'dni': '30505050',
        'estado_membresia': 'activa', 'apto_fisico': 'on',
    }, follow_redirects=True)

    with app.app_context():
        m = Miembro.query.filter_by(dni='30505050').first()
        assert m is not None
        assert m.apto_fisico is True
        assert m.ficha_medica_completa is False
        mid = m.id
        rol = Rol.query.filter_by(nombre='usuario').first()
        u = Usuario(email='mario@test.com', username='mario', id_rol=rol.id,
                    id_socix=mid, activo=True)
        u.set_password('mario1234')
        db.session.add(u)
        db.session.commit()

    # El administrador no completa ni ve la ficha del socio desde el portal
    assert admin_client.get('/usuario/ficha-medica').status_code in (302, 403)

    # El socio es obligado a completar la ficha médica
    client = admin_client
    client.get('/auth/logout')
    login = client.post('/auth/login', data={'email': 'mario@test.com', 'password': 'mario1234'})
    assert login.headers.get('Location') in ('/usuario/dashboard', '/usuario/ficha-medica')

    resp = client.get('/usuario/ficha-medica')
    assert resp.status_code == 200
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', resp.get_data(as_text=True)).group(1)
    resp = client.post('/usuario/ficha-medica', data={
        'csrf_token': token,
        'condiciones': [str(cond_id)],
        'contacto_emergencia_nombre': 'Ana Salud',
        'contacto_emergencia_telefono': '555-0000',
        'observaciones_medicas': 'Controlar intensidad',
        'fecha_nacimiento': '1990-05-04',
        'telefono': '11 4444-5555',
        'direccion': 'Av. Libertador 123',
        'alergia_tipo': ['medicamento'],
        'alergia_descripcion': ['Penicilina'],
        'alergia_reaccion': ['Urticaria'],
        'medicamento_nombre': ['Losartán'],
        'medicamento_dosis': ['50mg'],
        'medicamento_frecuencia': ['1 por día'],
        'medicamento_motivo': ['Presión'],
    }, follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        m = Miembro.query.get(mid)
        assert m.ficha_medica_completa is True
        assert m.contacto_emergencia_nombre == 'Ana Salud'
        assert m.telefono == '11 4444-5555'
        assert m.direccion == 'Av. Libertador 123'
        assert m.fecha_nacimiento.isoformat() == '1990-05-04'
        assert len(SocixCondicionMedica.query.filter_by(id_socix=mid, activa=True).all()) == 1
        assert len([a for a in m.alergias if a.activa]) == 1
        assert len([x for x in m.medicamentos if x.activa]) == 1
        assert m.apto_fisico is True

    # El admin edita el socio sin tocar los datos que modifica el socio
    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'admin@test.com', 'password': 'admin1234'})
    edit = client.post(f'/admin/miembros/{mid}/editar', data={
        'nombre': 'Mario', 'apellido': 'Salud', 'dni': '30505050',
        'estado_membresia': 'activa', 'apto_fisico': 'on',
    }, follow_redirects=True)
    assert edit.status_code == 200
    with app.app_context():
        m = Miembro.query.get(mid)
        assert m.telefono == '11 4444-5555'
        assert m.fecha_nacimiento.isoformat() == '1990-05-04'


def test_crear_rutina_para_socio_con_ec_y_sosten(admin_client, app):
    from werkzeug.datastructures import MultiDict

    from app.extensions import db
    from app.models import Ejercicio, Miembro, Plan, Rutina
    with app.app_context():
        plan = Plan.query.first()
        exs = Ejercicio.query.all()
        m = Miembro(nombre='Rut', apellido='Test', dni='30707070',
                    id_plan=plan.id, estado_membresia='activa')
        db.session.add(m)
        db.session.commit()
        mid = m.id
        ex_ids = [e.id for e in exs]

    data = MultiDict([
        ('nombre', 'Rutina de Rut'), ('dias_totales', '2'), ('tipo', 'rutina_principal'),
        ('objetivo', 'Fuerza'), ('nombre_dia_1', 'Empuje'), ('nombre_dia_2', 'Tirón'),
    ])
    for n in range(1, 4):
        data.add(f'ec_ejercicio_{n}', str(ex_ids[0]))
        data.add(f'ec_series_{n}', '2')
        data.add(f'ec_rep_{n}', '15')
        data.add(f'sosten_ejercicio_{n}', str(ex_ids[1]))
        data.add(f'sosten_series_{n}', '1')
        data.add(f'sosten_rep_{n}', '30s')
    for i in range(2):
        data.add('dia_numero', str(i + 1))
        data.add('exercise_id', str(ex_ids[i]))
        data.add('series', '3')
        data.add('repeticiones', '10')

    r = admin_client.post(f'/rutinas/socix/{mid}/nueva', data=data, follow_redirects=True)
    assert r.status_code == 200

    with app.app_context():
        rut = Rutina.query.filter_by(id_socix=mid, es_template=False).first()
        assert rut is not None
        assert rut.estado == 'asignada'
        assert len(rut.dias) == 2
        assert len(rut.precalentamientos) == 3
        assert len(rut.sostenes) == 3
        assert rut.precalentamientos[0].id_rutina_dia is None


def test_actividad_entrenador_y_exclusividad_de_socios(admin_client, app):
    import json

    from app.extensions import db
    from app.models import (
        ActividadGrupal,
        Entrenador,
        Miembro,
        MiembroActividadGrupal,
        Plan,
    )

    e = Entrenador(nombre='Paula', apellido='Ríos', dni='30202020', especialidad='Funcional')
    db.session.add(e)
    db.session.commit()
    entrenador_id = e.id

    r = admin_client.post('/actividades/nueva', data={
        'nombre': 'Funcional Mix', 'disciplina': 'Cross',
        'entrenador_id': str(entrenador_id),
        'horarios_json': json.dumps([{'dia': 'Lunes', 'clases': [{'inicio': '10:00', 'fin': '11:30'}]}]),
    }, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        act = ActividadGrupal.query.filter_by(nombre='Funcional Mix').first()
        assert act is not None
        assert act.id_entrenador == entrenador_id
        assert act.entrenador.nombre == 'Paula'
        act_id = act.id

        plan2 = Plan.query.filter_by(tipo_plan='2_dias').first()
        plan_full = Plan.query.filter_by(tipo_plan='completo').first()
        m_sin_mezcla = Miembro(dni='30987654', nombre='Rita', apellido='Díaz',
                               id_plan=plan2.id, estado_membresia='activa')
        m_mixto = Miembro(dni='30987655', nombre='Nahuel', apellido='Paz',
                          id_plan=plan_full.id, estado_membresia='activa')
        db.session.add_all([m_sin_mezcla, m_mixto])
        db.session.commit()
        id_sin_mezcla, id_mixto = m_sin_mezcla.id, m_mixto.id

    # Plan sin mezcla y elección por defecto (rutina): no se puede inscribir
    r = admin_client.post(f'/actividades/{act_id}/socios',
                          data={'socio_id': id_sin_mezcla}, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        assert MiembroActividadGrupal.query.filter_by(
            id_socix=id_sin_mezcla, id_actividad_grupal=act_id, activa=True).first() is None

    # Plan completo: sí se puede inscribir
    r = admin_client.post(f'/actividades/{act_id}/socios',
                          data={'socio_id': id_mixto}, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        assert MiembroActividadGrupal.query.filter_by(
            id_socix=id_mixto, id_actividad_grupal=act_id, activa=True).first() is not None
        assert Miembro.query.get(id_mixto).es_mixto() is True
        assert Miembro.query.get(id_mixto).bloqueado_para_rutina is False

    # El socio sin mezcla elige "grupal" -> recién ahí se puede inscribir
    with app.app_context():
        Miembro.query.get(id_sin_mezcla).elegir_orientacion('grupal')
        db.session.commit()
    r = admin_client.post(f'/actividades/{act_id}/socios',
                          data={'socio_id': id_sin_mezcla}, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        m = Miembro.query.get(id_sin_mezcla)
        assert m.bloqueado_para_rutina is True
        assert MiembroActividadGrupal.query.filter_by(
            id_socix=id_sin_mezcla, id_actividad_grupal=act_id, activa=True).first() is not None

    # Con la rutina bloqueada no se le puede crear una
    r = admin_client.get(f'/rutinas/socix/{id_sin_mezcla}/nueva')
    assert r.status_code == 302
    assert r.headers['Location'].endswith('/admin/miembros')


def test_socio_elige_orientacion_y_historial(admin_client, app):
    import re as _re

    from app.extensions import db
    from app.models import Miembro, Plan, Rol, Usuario

    with app.app_context():
        plan2 = Plan.query.filter_by(tipo_plan='2_dias').first()
        m = Miembro(dni='30987656', nombre='Sofía', apellido='Luna', id_plan=plan2.id,
                    estado_membresia='activa', ficha_medica_completa=True)
        db.session.add(m)
        db.session.commit()
        mid = m.id
        rol = Rol.query.filter_by(nombre='usuario').first()
        u = Usuario(email='sofia@test.com', username='sofia', id_rol=rol.id,
                    id_socix=mid, activo=True)
        u.set_password('sofia1234')
        db.session.add(u)
        db.session.commit()

    # El admin ve el historial de rutinas del socio
    r = admin_client.get(f'/rutinas/socix/{mid}')
    assert r.status_code == 200

    # El socio elige en /usuario/plan
    client = admin_client
    client.get('/auth/logout')
    login = client.post('/auth/login', data={'email': 'sofia@test.com', 'password': 'sofia1234'})
    assert login.headers.get('Location') in ('/usuario/dashboard', '/usuario/ficha-medica')
    r = client.get('/usuario/plan')
    assert r.status_code == 200
    token = _re.search(r'name="csrf_token"[^>]*value="([^"]+)"', r.get_data(as_text=True)).group(1)

    r = client.post('/usuario/plan', data={'csrf_token': token, 'orientacion': 'grupal'},
                    follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        m = Miembro.query.get(mid)
        assert m.plan_orientacion_elegida == 'grupal'
        assert m.bloqueado_para_rutina is True
        assert m.puede_inscribirse_actividades() is True

    r = client.post('/usuario/plan', data={'csrf_token': token, 'orientacion': 'rutina'},
                    follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        m = Miembro.query.get(mid)
        assert m.plan_orientacion_elegida == 'rutina'
        assert m.bloqueado_para_rutina is False
        assert m.puede_inscribirse_actividades() is False


def test_campanita_notificaciones_y_entrenador_de_actividad(admin_client, app):
    import json
    import re as _re

    from app.extensions import db
    from app.models import ActividadGrupal, Entrenador, Miembro, Plan, Rutina

    # Rutina terminada + socio sin ficha -> deben aparecer en la campanita
    with app.app_context():
        plan = Plan.query.filter_by(tipo_plan='completo').first()
        m = Miembro(dni='30123456', nombre='Vera', apellido='Ruiz', id_plan=plan.id,
                    estado_membresia='activa', ficha_medica_completa=False)
        db.session.add(m)
        db.session.flush()
        r = Rutina(nombre=None, id_socix=m.id, dias_totales=2, estado='completa',
                   es_template=False, activa=False)
        db.session.add(r)
        db.session.commit()

    r = admin_client.get('/admin/dashboard')
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'dropdown-menu dropdown-menu-end notif-menu' in html
    assert html.count('notif-item') >= 2
    assert 'ficha(s) médica(s) pendiente(s)' in html
    assert 'Notificaciones' in html

    # Entrenador a cargo de la actividad (alta desde la actividad)
    e = Entrenador(nombre='Hugo', apellido='Sandoval', dni='30777888', activo=True)
    db.session.add(e)
    db.session.commit()
    entrenador_id = e.id

    r = admin_client.post('/actividades/nueva', data={
        'nombre': 'Yoga', 'disciplina': 'Yoga', 'entrenador_id': str(entrenador_id),
        'horarios_json': json.dumps([{'dia': 'Martes', 'clases': [{'inicio': '09:00', 'fin': '10:00'}]}]),
    }, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        act = ActividadGrupal.query.filter_by(nombre='Yoga').first()
        assert act is not None and act.id_entrenador == entrenador_id
        act_id = act.id
        assert act.entrenador.nombre == 'Hugo'

    # La edición muestra y guarda el entrenador
    form = admin_client.get(f'/actividades/{act_id}/editar').get_data(as_text=True)
    assert 'name="entrenador_id"' in form
    assert _re.search(rf'<option value="{entrenador_id}" selected', form)

    # Y se puede asignar (y quitar) desde el formulario del entrenador
    form = admin_client.get(f'/admin/entrenadores/{entrenador_id}/editar').get_data(as_text=True)
    assert 'name="actividades"' in form
    admin_client.post(f'/admin/entrenadores/{entrenador_id}/editar', data={
        'nombre': 'Hugo', 'apellido': 'Sandoval', 'activo': 'on', 'actividades': str(act_id),
    }, follow_redirects=True)
    with app.app_context():
        assert ActividadGrupal.query.get(act_id).id_entrenador == entrenador_id
    admin_client.post(f'/admin/entrenadores/{entrenador_id}/editar', data={
        'nombre': 'Hugo', 'apellido': 'Sandoval', 'activo': 'on',
    }, follow_redirects=True)
    with app.app_context():
        assert ActividadGrupal.query.get(act_id).id_entrenador is None


def test_calendario_admin_drag_resize_y_calendario_socio(admin_client, app):
    import json
    import re as _re

    from app.extensions import db
    from app.models import Horario, Miembro, Plan, Rol, Usuario

    r = admin_client.post('/actividades/nueva', data={
        'nombre': 'Spinning', 'disciplina': 'Ciclismo',
        'horarios_json': json.dumps([
            {'dia': 'Lunes', 'clases': [{'inicio': '09:00', 'fin': '10:00'}]},
            {'dia': 'Jueves', 'clases': [{'inicio': '13:30', 'fin': '14:30'}]},
        ]),
    }, follow_redirects=True)
    assert r.status_code == 200

    # Solo quedan dos vistas: lista y calendario
    html = admin_client.get('/actividades/').get_data(as_text=True)
    assert 'vista=lista' in html and 'vista=calendario' in html
    assert 'vista=dias' not in html

    # Vista calendario: grilla de media hora y chips arrastrables
    vista = admin_client.get('/actividades/?vista=calendario').get_data(as_text=True)
    assert 'cal-grid' in vista and 'cal-chip' in vista
    assert '08:30' in vista and '09:00' in vista          # fracciones de media hora
    assert 'cal-chip-resize' in vista                     # redimensionar duración
    assert 'draggable="true"' in vista                    # arrastrar a otro día
    assert '13:30–14:30' in vista

    csrf = _re.search(r'data-csrf="([^"]+)"', vista).group(1)

    with app.app_context():
        horario = Horario.query.filter_by(dia_semana='Lunes').first()
        horario_id = horario.id

    # Mover a otro día (drag & drop)
    r = admin_client.post(f'/actividades/horarios/{horario_id}/mover',
                          json={'dia_semana': 'Viernes'}, headers={'X-CSRFToken': csrf})
    assert r.status_code == 200 and r.get_json()['ok'] is True
    with app.app_context():
        assert Horario.query.get(horario_id).dia_semana == 'Viernes'

    # Redimensionar: 09:00 -> 10:30 (una hora y media)
    r = admin_client.post(f'/actividades/horarios/{horario_id}/duracion',
                          json={'hora_fin': '10:30'}, headers={'X-CSRFToken': csrf})
    assert r.status_code == 200
    assert r.get_json() == {'actividad': 'Spinning', 'dia': 'Viernes',
                            'inicio': '09:00', 'fin': '10:30', 'ok': True}

    # La duración mínima es 1 hora
    r = admin_client.post(f'/actividades/horarios/{horario_id}/duracion',
                          json={'hora_fin': '09:30'}, headers={'X-CSRFToken': csrf})
    assert r.status_code == 400
    r = admin_client.post(f'/actividades/horarios/{horario_id}/duracion',
                          json={'hora_fin': '09:15'}, headers={'X-CSRFToken': csrf})
    assert r.status_code == 400

    # Calendario semanal del socio (mobile first, solo chips)
    with app.app_context():
        plan_full = Plan.query.filter_by(tipo_plan='completo').first()
        m = Miembro(dni='30555111', nombre='Roco', apellido='Vidal', id_plan=plan_full.id,
                    estado_membresia='activa', ficha_medica_completa=True)
        db.session.add(m)
        db.session.commit()
        rol = Rol.query.filter_by(nombre='usuario').first()
        u = Usuario(email='roco@test.com', username='roco', id_rol=rol.id,
                    id_socix=m.id, activo=True)
        u.set_password('roco1234')
        db.session.add(u)
        db.session.commit()

    client = admin_client
    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'roco@test.com', 'password': 'roco1234'})
    r = client.get('/usuario/actividades')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'cal-grid' in html and 'es-socio' in html
    assert 'cal-chip' in html and '13:30' in html
    assert 'cal-detalle' in html                      # popup con el detalle
    assert 'data-entrenador' in html
    assert 'card stat-card' not in html               # se quitó la lista al final


def _crear_socio_login(app, client, dni, nombre, apellido, email=None, plan_nombre=None,
                       ficha=True):
    """Crea un socio (con usuario si se pasa email) y lo deja logueado en `client`."""
    from app.extensions import db
    from app.models import Miembro, Plan, Rol, Usuario

    with app.app_context():
        plan = Plan.query.filter_by(nombre=plan_nombre).first() if plan_nombre else None
        m = Miembro(dni=dni, nombre=nombre, apellido=apellido,
                    nombre_mostrar=f'{nombre} {apellido}',
                    id_plan=plan.id if plan else None,
                    estado='activo', estado_membresia='activa',
                    ficha_medica_completa=ficha)
        db.session.add(m)
        db.session.commit()
        mid = m.id
        if email:
            rol = Rol.query.filter_by(nombre='usuario').first()
            u = Usuario(email=email, username=f'u{dni}', id_rol=rol.id,
                        id_socix=mid, activo=True)
            u.set_password('secret123')
            db.session.add(u)
            db.session.commit()
            client.get('/auth/logout')
            client.post('/auth/login', data={'email': email, 'password': 'secret123'})
    return mid


def test_familia_socio_crea_familia(app, client):
    """El socio responsable crea su familia desde /pagos (mínimo 2 miembros)."""
    from app.extensions import db
    from app.models import Familia, Miembro, Plan

    resp_id = _crear_socio_login(app, client, '30111222', 'Roberto', 'Gómez',
                                 email='roberto@test.com')
    with app.app_context():
        m2 = Miembro(dni='30111333', nombre='Ana', apellido='Gómez',
                     nombre_mostrar='Ana Gómez', estado='activo', estado_membresia='activa')
        m3 = Miembro(dni='30111444', nombre='Luis', apellido='Gómez',
                     nombre_mostrar='Luis Gómez', estado='activo', estado_membresia='activa')
        db.session.add_all([m2, m3])
        db.session.commit()
        id2, id3 = m2.id, m3.id
        p2 = Plan.query.filter_by(tipo_plan='2_dias').first().id
        p3 = Plan.query.filter_by(tipo_plan='3_dias').first().id

    # El portal muestra la opción de ser responsable Y el editor ya cargado
    # (al tildar el checkbox se muestra de inmediato, sin recargar)
    r = client.get('/pagos/')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'Soy responsable de pago familiar' in html
    assert 'id="editor-familia"' in html          # el editor está en el DOM
    assert 'id="check-responsable"' in html
    assert 'id="buscador-socios"' in html         # buscador de miembros listo

    # Guardar con solo 1 miembro -> rechazado (mínimo 2)
    r = client.post('/pagos/familia/guardar', data={
        'miembro_id': [str(id2)], 'plan_id': [str(p2)],
    }, follow_redirects=True)
    assert b'al menos 2 miembros' in r.data
    with app.app_context():
        assert Familia.query.count() == 0

    # Guardar con 2 miembros -> OK
    r = client.post('/pagos/familia/guardar', data={
        'nombre_familia': 'Familia Gómez',
        'miembro_id': [str(id2), str(id3)],
        'plan_id': [str(p2), str(p3)],
    }, follow_redirects=True)
    assert r.status_code == 200
    assert 'Familia guardada' in r.get_data(as_text=True)

    with app.app_context():
        resp = Miembro.query.get(resp_id)
        f = Familia.query.first()
        assert f is not None
        assert f.nombre == 'Familia Gómez'
        assert f.id_responsable == resp_id
        # El responsable quedó con el plan familiar y solo paga
        assert resp.es_responsable_pago is True
        assert resp.plan.es_familiar() is True
        assert resp.puede_rutina() is False
        assert resp.puede_inscribirse_actividades() is False
        # Los miembros quedaron en la familia con su plan propio
        m2x, m3x = Miembro.query.get(id2), Miembro.query.get(id3)
        assert m2x.id_familia == f.id and m2x.plan.tipo_plan == '2_dias'
        assert m3x.id_familia == f.id and m3x.plan.tipo_plan == '3_dias'
        assert m2x.es_responsable_pago is False

    # Reflejado en el admin: listado de familias
    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'admin@test.com', 'password': 'admin1234'})
    r = client.get('/admin/familias')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'Familia Gómez' in html and 'Roberto' in html


def test_familia_rechaza_miembro_de_otra_familia(app, client):
    from app.extensions import db
    from app.models import Familia, Miembro, Plan

    _crear_socio_login(app, client, '30222111', 'Paula', 'Ríos', email='paula@test.com')
    with app.app_context():
        # familia 1 ya existente con un miembro
        r1 = Miembro(dni='30222112', nombre='Fam1', apellido='Uno', estado='activo')
        otrom = Miembro(dni='30222113', nombre='Disputa', apellido='Solo', estado='activo')
        db.session.add_all([r1, otrom])
        db.session.commit()
        pfam = Plan.query.filter_by(tipo_plan='familiar').first()
        fam1 = Familia(nombre='Familia Uno', id_responsable=r1.id, id_plan_familiar=pfam.id)
        db.session.add(fam1)
        db.session.flush()
        r1.es_responsable_pago = True
        r1.id_familia = fam1.id
        otrom.id_familia = fam1.id
        db.session.commit()
        id_disputa = otrom.id
        p2 = Plan.query.filter_by(tipo_plan='2_dias').first().id

    # Otro socio intenta agregar a un miembro que ya está en familia 1
    with app.app_context():
        extra = Miembro(dni='30222114', nombre='Extra', apellido='Dos', estado='activo')
        db.session.add(extra)
        db.session.commit()
        id_extra = extra.id

    r = client.post('/pagos/familia/guardar', data={
        'miembro_id': [str(id_disputa), str(id_extra)],
        'plan_id': [str(p2), str(p2)],
    }, follow_redirects=True)
    assert 'ya pertenece a otra familia' in r.get_data(as_text=True)
    with app.app_context():
        from app.models import Usuario
        paula = Usuario.query.filter_by(email='paula@test.com').first()
        assert paula.miembro.id_familia is None   # no se creó su familia


def test_cuota_familia_recargo_y_descuento(app):
    """Ejemplo del negocio: plan 2 días ($40000) hasta el 10 = $37000; desde el 11 = $44000."""
    from datetime import date
    from decimal import Decimal

    from app.extensions import db
    from app.models import Familia, Miembro, Plan
    from app.pagos import services

    with app.app_context():
        p2 = Plan.query.filter_by(tipo_plan='2_dias').first()
        p2.precio = Decimal('40000')
        resp = Miembro(dni='30333111', nombre='Caro', apellido='Fam', estado='activo')
        m1 = Miembro(dni='30333112', nombre='Hijo', apellido='Fam', estado='activo')
        m2 = Miembro(dni='30333113', nombre='Hija', apellido='Fam', estado='activo')
        db.session.add_all([resp, m1, m2])
        db.session.flush()
        pfam = Plan.query.filter_by(tipo_plan='familiar').first()
        fam = Familia(nombre='Familia Fam', id_responsable=resp.id, id_plan_familiar=pfam.id)
        db.session.add(fam)
        db.session.flush()
        resp.id_familia = fam.id
        resp.es_responsable_pago = True
        resp.id_plan = pfam.id
        for m in (m1, m2):
            m.id_familia = fam.id
            m.id_plan = p2.id
        db.session.commit()

        # Hasta el día 10: precio - 3000 por miembro
        total, lineas = services.cuota_familia(fam, fecha=date(2026, 10, 10))
        cobrables = [ln for ln in lineas if ln['monto'] > 0]
        assert len(cobrables) == 2
        assert cobrables[0]['monto'] == Decimal('37000')   # 40000 - 3000
        assert cobrables[0]['descuento'] == Decimal('3000')
        assert total == Decimal('74000')

        # Desde el día 11: recargo 4000 por plan y se pierde el descuento
        total, lineas = services.cuota_familia(fam, fecha=date(2026, 10, 11))
        cobrables = [ln for ln in lineas if ln['monto'] > 0]
        assert cobrables[0]['monto'] == Decimal('44000')   # 40000 + 4000
        assert cobrables[0]['recargo'] == Decimal('4000')
        assert cobrables[0]['descuento'] == Decimal('0')
        assert total == Decimal('88000')

        # El responsable tiene línea de monto 0 (su membresía se cubre al pagar)
        resp_linea = [ln for ln in lineas if ln['miembro'].id == resp.id]
        assert len(resp_linea) == 1
        assert resp_linea[0]['monto'] == Decimal('0')

        # Pago en efectivo rinde membresías a todos
        total, lineas = services.cuota_familia(fam, fecha=date(2026, 10, 5))
        pago = services.pagar_efectivo(resp, lineas, fecha=date(2026, 10, 5))
        db.session.refresh(resp)
        assert resp.estado_membresia == 'activa'
        assert resp.fecha_vencimiento_membresia is not None
        assert m1.fecha_vencimiento_membresia is not None
        assert len(pago.detalles) == 3  # 2 cobrables + responsable


def test_miembro_familia_no_paga(app, client):
    """El miembro de una familia ve de quién es y no paga desde su portal."""
    from app.extensions import db
    from app.models import Familia, Miembro, Plan

    _crear_socio_login(app, client, '30444111', 'Nora', 'Vega', email='nora@test.com')
    with app.app_context():
        m1 = Miembro(dni='30444112', nombre='Pepa', apellido='Vega', estado='activo',
                     estado_membresia='activa', ficha_medica_completa=True)
        m2 = Miembro(dni='30444113', nombre='Tito', apellido='Vega', estado='activo',
                     estado_membresia='activa')
        db.session.add_all([m1, m2])
        db.session.commit()
        id1 = m1.id
        p2 = Plan.query.filter_by(tipo_plan='2_dias').first().id
        p3 = Plan.query.filter_by(tipo_plan='3_dias').first().id

    # Intento inválido con 1 solo miembro -> no se crea
    client.post('/pagos/familia/guardar', data={
        'miembro_id': [str(id1)],
        'plan_id': [str(p2)],
    }, follow_redirects=True)
    with app.app_context():
        assert Familia.query.count() == 0
    # Con 2 sí
    with app.app_context():
        m3 = Miembro(dni='30444114', nombre='Rita', apellido='Vega', estado='activo',
                     estado_membresia='activa')
        db.session.add(m3)
        db.session.commit()
        id3 = m3.id
    client.post('/pagos/familia/guardar', data={
        'miembro_id': [str(id1), str(id3)],
        'plan_id': [str(p2), str(p3)],
    }, follow_redirects=True)
    with app.app_context():
        assert Familia.query.count() == 1

    # Pepa (miembro) entra a sus pagos
    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'roberto@test.com', 'password': 'secret123'})  # no existe
    # login como Pepa: crearle usuario
    with app.app_context():
        from app.models import Rol, Usuario
        pepa = Miembro.query.get(id1)
        rol = Rol.query.filter_by(nombre='usuario').first()
        if not pepa.usuario:
            u = Usuario(email='pepa@test.com', username='pepa', id_rol=rol.id,
                        id_socix=pepa.id, activo=True)
            u.set_password('secret123')
            db.session.add(u)
            db.session.commit()
    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'pepa@test.com', 'password': 'secret123'})
    r = client.get('/pagos/')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'la gestiona el responsable' in html or 'Responsable: Nora' in html
    assert 'Pagar con MercadoPago' not in html

    # Intentar pagar igual -> bloqueado, no se crea pago
    r = client.post('/pagos/iniciar', data={'periodo': '2026-10'}, follow_redirects=True)
    assert 'la gestiona el responsable' in r.get_data(as_text=True)
    with app.app_context():
        from app.models import Pago
        assert Pago.query.filter_by(id_socix=id1).count() == 0


def test_perfil_socio_nombre_mostrar_y_password(app, client):
    from app.models import Miembro

    mid = _crear_socio_login(app, client, '30555111', 'Ana', 'Sosa', email='ana@test.com')

    r = client.get('/usuario/perfil')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'Nombre a mostrar' in html

    # Editar nombre a mostrar
    r = client.post('/usuario/perfil', data={'nombre_mostrar': 'Anita S.'},
                    follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        m = Miembro.query.get(mid)
        assert m.nombre_mostrar == 'Anita S.'

    # Cambiar contraseña desde el perfil
    r = client.post('/auth/cambiar-password', data={
        'password_actual': 'secret123',
        'password_nueva': 'nuevaclave1',
        'password_confirmar': 'nuevaclave1',
    }, follow_redirects=True)
    assert r.status_code == 200
    client.get('/auth/logout')
    r = client.post('/auth/login', data={'email': 'ana@test.com', 'password': 'nuevaclave1'})
    assert r.headers.get('Location') in ('/usuario/dashboard', '/usuario/ficha-medica', '/usuario/perfil')


def test_admin_no_edita_nombre_mostrar(app, admin_client):
    """El admin ve el nombre a mostrar pero no lo puede editar."""
    from app.extensions import db
    from app.models import Miembro

    mid = _crear_socio_login(app, admin_client, '30666111', 'Vera', 'Paz', plan_nombre='Plan 2 días')
    with app.app_context():
        m = Miembro.query.get(mid)
        m.nombre_mostrar = 'Verita'
        db.session.commit()

    r = admin_client.get(f'/admin/miembros/{mid}/editar')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'name="nombre_mostrar"' not in html   # sin input editable
    assert 'Verita' in html                      # visible (solo lectura)

    # El form del admin no incluye nombre_mostrar: al guardar no se pisa
    r = admin_client.post(f'/admin/miembros/{mid}/editar', data={
        'dni': '30666111', 'nombre': 'Vera', 'apellido': 'Paz',
        'email': '', 'plan_id': '',
    }, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        m2 = Miembro.query.get(mid)
        assert m2.nombre_mostrar == 'Verita'


def test_entrenador_ve_todo_menos_finanzas(app, client):
    from app.extensions import db
    from app.models import Rol, Usuario

    with app.app_context():
        rol = Rol.query.filter_by(nombre='entrenador').first()
        u = Usuario(email='ent@test.com', username='mrivas', id_rol=rol.id, activo=True)
        u.set_password('secret123')
        db.session.add(u)
        db.session.commit()

    client.post('/auth/login', data={'email': 'ent@test.com', 'password': 'secret123'})

    # Ve todo el backoffice…
    assert client.get('/admin/dashboard').status_code == 200
    assert client.get('/admin/miembros').status_code == 200
    assert client.get('/admin/familias').status_code == 200
    assert client.get('/actividades/').status_code == 200
    # …pero no finanzas
    assert client.get('/admin/pagos').status_code == 403
    assert client.get('/admin/pagos/export?mes=2026-10').status_code == 403


def test_familia_responsable_elige_plan_propio(app, client):
    """El responsable también puede elegir su propio plan (o quedarse solo pagando)."""
    from datetime import date
    from decimal import Decimal

    from app.extensions import db
    from app.models import Familia, Miembro, Plan
    from app.pagos import services

    resp_id = _crear_socio_login(app, client, '30777111', 'Gus', 'Ruiz',
                                 email='gus@test.com', plan_nombre='Plan 2 días')
    with app.app_context():
        m1 = Miembro(dni='30777112', nombre='Vera', apellido='Ruiz', estado='activo',
                     estado_membresia='activa')
        m2 = Miembro(dni='30777113', nombre='Nico', apellido='Ruiz', estado='activo',
                     estado_membresia='activa')
        db.session.add_all([m1, m2])
        db.session.commit()
        id1, id2 = m1.id, m2.id
        p2 = Plan.query.filter_by(tipo_plan='2_dias').first()
        p3 = Plan.query.filter_by(tipo_plan='3_dias').first()
        p2.precio = Decimal('40000')
        p3.precio = Decimal('44000')
        db.session.commit()
        p2_id, p3_id = p2.id, p3.id

    # Responsable con plan propio (2 días) + 2 miembros
    r = client.post('/pagos/familia/guardar', data={
        'nombre_familia': 'Familia Ruiz',
        'responsable_plan_id': str(p2_id),
        'miembro_id': [str(id1), str(id2)],
        'plan_id': [str(p3_id), str(p2_id)],
    }, follow_redirects=True)
    assert 'Familia guardada' in r.get_data(as_text=True)

    with app.app_context():
        resp = Miembro.query.get(resp_id)
        familia = Familia.query.first()
        # El responsable quedó con su plan propio y SÍ puede entrenar
        assert resp.es_responsable_pago is True
        assert resp.plan.tipo_plan == '2_dias'
        assert resp.puede_rutina() is True
        # ...y los miembros con los suyos
        assert Miembro.query.get(id1).plan.tipo_plan == '3_dias'
        assert Miembro.query.get(id2).plan.tipo_plan == '2_dias'

        # La cuota incluye al responsable: 3 cobrables (antes del día 10: -3000 c/u)
        total, lineas = services.cuota_familia(familia, fecha=date(2026, 10, 5))
        cobrables = [ln for ln in lineas if ln['monto'] > 0]
        assert len(cobrables) == 3
        assert total == Decimal('37000') + Decimal('41000') + Decimal('37000')

    # Admin lo ve reflejado con su plan
    client.get('/auth/logout')
    client.post('/auth/login', data={'email': 'admin@test.com', 'password': 'admin1234'})
    html = client.get('/admin/familias').get_data(as_text=True)
    assert 'Familia Ruiz' in html and 'Plan 2' in html


def test_cobrar_precarga_formulario(app, admin_client):
    """El botón Cobrar (?cargar=id) precarga socio y monto en el form de cobro."""
    from datetime import date

    from app.extensions import db
    from app.models import Miembro, Plan

    with app.app_context():
        plan = Plan.query.filter_by(tipo_plan='2_dias').first()
        m = Miembro(dni='30888111', nombre='Omar', apellido='Díaz',
                    nombre_mostrar='Omar Díaz', estado='activo',
                    estado_membresia='vencida', fecha_inicio=date.today(),
                    id_plan=plan.id)
        db.session.add(m)
        db.session.commit()
        mid = m.id

    # Precarga: socio seleccionado + monto del plan (sin mora si es antes del 10... usamos el actual)
    r = admin_client.get(f'/admin/pagos?cargar={mid}#form-cobro')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert f'value="{mid}"' in html and 'selected' in html   # opción del socio tildada
    assert 'Cargado para' in html                            # aviso de precarga
    assert 'monto sugerido' in html
    assert 'id="form-cobro"' in html                         # ancla del form

    # El botón Cobrar de la sección deudores apunta a la precarga
    html_deudores = admin_client.get('/admin/pagos').get_data(as_text=True)
    assert f'cargar={mid}' in html_deudores


def test_registrar_pago_efectivo_individual(admin_client, app):
    """POST /admin/pagos/nuevo para un socio individual (regresión del KeyError: 0)."""
    from datetime import date, timedelta
    from decimal import Decimal

    from app.extensions import db
    from app.models import Miembro, Pago, Plan

    with app.app_context():
        plan = Plan.query.filter_by(tipo_plan='2_dias').first()
        m = Miembro(dni='30999111', nombre='Ivo', apellido='Paz',
                    nombre_mostrar='Ivo Paz', estado='activo',
                    estado_membresia='vencida', fecha_inicio=date.today(),
                    fecha_vencimiento_membresia=date.today() - timedelta(days=5),
                    id_plan=plan.id)
        db.session.add(m)
        db.session.commit()
        mid = m.id

    # Sin monto personalizado: usa el precio del plan
    r = admin_client.post('/admin/pagos/nuevo', data={
        'socio_id': str(mid), 'periodo': date.today().strftime('%Y-%m'),
        'metodo': 'efectivo',
    }, follow_redirects=True)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'registrado' in html
    with app.app_context():
        pago = Pago.query.filter_by(id_socix=mid).first()
        assert pago is not None
        assert pago.estado == 'aprobado'
        # monto = precio del plan (+ recargo si hoy es después del día 10)
        m2 = Miembro.query.get(mid)
        assert m2.estado_membresia == 'activa'
        assert m2.fecha_vencimiento_membresia > date.today()
        assert len(pago.detalles) == 1
        assert pago.detalles[0].id_socix == mid

    # Con monto personalizado (descuento de la mañana): pisa el total
    r = admin_client.post('/admin/pagos/nuevo', data={
        'socio_id': str(mid), 'periodo': date.today().strftime('%Y-%m'),
        'metodo': 'efectivo', 'monto': '35000', 'forzar': '1',
    }, follow_redirects=True)
    assert r.status_code == 200
    with app.app_context():
        pagos = (Pago.query.filter_by(id_socix=mid)
                 .order_by(Pago.id.desc()).all())
        assert pagos[0].monto == Decimal('35000')


def test_iniciar_pago_online_individual(admin_client, app):
    """El socio individual puede iniciar el pago online sin romperse (cuota_solo -> lista)."""
    from unittest.mock import patch

    from app.extensions import db
    from app.models import Miembro, Pago, Plan, Rol, Usuario

    with app.app_context():
        plan = Plan.query.filter_by(tipo_plan='2_dias').first()
        m = Miembro(dni='30999222', nombre='Ema', apellido='Sol',
                    nombre_mostrar='Ema Sol', estado='activo',
                    estado_membresia='activa', ficha_medica_completa=True,
                    id_plan=plan.id)
        db.session.add(m)
        db.session.commit()
        mid = m.id
        rol = Rol.query.filter_by(nombre='usuario').first()
        u = Usuario(email='ema@test.com', username='emasol', id_rol=rol.id,
                    id_socix=mid, activo=True)
        u.set_password('secret123')
        db.session.add(u)
        db.session.commit()
        precio = plan.precio

    admin_client.get('/auth/logout')
    admin_client.post('/auth/login', data={'email': 'ema@test.com', 'password': 'secret123'})

    with patch('app.pagos.routes.mercadopago.crear_preferencia',
               return_value={'id': 'pref-test-1'}) as mock_pref, \
         patch('app.pagos.routes.mercadopago.init_point',
               return_value='https://mp.test/checkout'):
        r = admin_client.post('/pagos/iniciar',
                              data={'periodo': __import__('datetime').date.today().strftime('%Y-%m')})
        assert r.status_code == 302
        assert r.headers['Location'] == 'https://mp.test/checkout'
        assert mock_pref.called

    with app.app_context():
        pago = Pago.query.filter_by(id_socix=mid).first()
        assert pago is not None
        assert pago.estado == 'pendiente'
        assert pago.id_preferencia_mp == 'pref-test-1'
        assert len(pago.detalles) == 1          # cuota_solo ahora devuelve lista
        from decimal import Decimal

        from app.pagos import services as pagos_services
        # Precio + recargo si hoy pasó el día límite (la fecha real varía)
        esperado = precio + (pagos_services.recargo_mora()
                             if pagos_services.mora_aplica() else 0)
        assert pago.monto == Decimal(str(esperado))


def test_tablero_analitica(admin_client, app):
    """Tablero analítico: KPIs, gráficos e ingresos históricos (admin only)."""
    import json
    import re as _re
    from datetime import date, datetime
    from decimal import Decimal

    from app.extensions import db
    from app.models import Miembro, Pago, Plan, Rutina

    hoy = date.today()
    with app.app_context():
        plan = Plan.query.filter_by(tipo_plan='2_dias').first()
        m = Miembro(dni='31111001', nombre='Tina', apellido='Roa',
                    nombre_mostrar='Tina Roa', estado='activo',
                    estado_membresia='activa', fecha_inicio=hoy, id_plan=plan.id)
        db.session.add(m)
        db.session.flush()
        db.session.add(Pago(id_socix=m.id, monto=Decimal('15000'), fecha_pago=hoy,
                            estado='aprobado', metodo='efectivo',
                            periodo=hoy.strftime('%Y-%m'), concepto='Cuota test'))
        # Fecha local dentro de la ventana de 12 meses (evita desfasaje UTC/mock)
        completada = datetime(hoy.year, hoy.month, hoy.day, 12, 0)
        db.session.add(Rutina(id_socix=m.id, mes=hoy.month, numero=1, dias_totales=2,
                              tipo='rutina_principal', es_template=False,
                              estado='completa', fecha_completada=completada))
        db.session.add(Rutina(id_socix=m.id, mes=hoy.month, numero=2, dias_totales=2,
                              tipo='rutina_principal', es_template=False,
                              estado='en_proceso'))
        db.session.commit()

    r = admin_client.get('/admin/analitica')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    for marca in ['Tablero analítico', 'chAltas', 'chPlanes', 'chActividades',
                  'chRutEstados', 'chRutMes', 'chIngresos', 'chMetodos',
                  'Detalle histórico de ingresos', 'Medios de pago']:
        assert marca in html, marca
    assert 'chart.umd.min.js' in html   # Chart.js

    match = _re.search(
        r'<script id="datos-analitica" type="application/json">(.*?)</script>',
        html, _re.S)
    assert match, 'JSON de datos no encontrado'
    datos = json.loads(match.group(1))

    # Ingresos: el pago de este mes entra en la última posición
    assert datos['ingresos_mes'][-1] == 15000.0
    assert datos['pagos_mes'][-1] == 1
    assert 'efectivo' in datos['metodos']['labels']
    # Altas: la socia dio de alta hoy
    assert datos['altas'][-1] >= 1
    # Rutinas: estados y serie mensual
    assert 'Completadas' in datos['rutinas_estados']['labels']
    assert 'En proceso' in datos['rutinas_estados']['labels']
    assert sum(datos['rutinas_completadas']) >= 1
    # Tabla histórica: 12 filas y total del mes actual
    assert len(datos['tabla']) == 12
    assert datos['tabla'][-1]['total'] == 15000.0

    # Entrenador no ve finanzas -> sin tablero
    admin_client.get('/auth/logout')
    with app.app_context():
        from app.models import Rol, Usuario
        rol = Rol.query.filter_by(nombre='entrenador').first()
        u = Usuario(email='ana@test.com', username='anarivas', id_rol=rol.id, activo=True)
        u.set_password('secret123')
        db.session.add(u)
        db.session.commit()
    admin_client.post('/auth/login', data={'email': 'ana@test.com', 'password': 'secret123'})
    assert admin_client.get('/admin/analitica').status_code == 403


def test_admin_principal_permisos_y_rol(app, admin_client):
    """ADMIN_PRINCIPAL gestiona accesos: permisos por sección, otorga admin
    solo a entrenadores y nunca a socios."""
    from app.extensions import db
    from app.models import Miembro, Plan, Rol, Usuario
    from app.utils.permisos import SECCIONES

    app.config['ADMIN_PRINCIPAL'] = 'admin@test.com'

    with app.app_context():
        rol_ent = Rol.query.filter_by(nombre='entrenador').first()
        e = Usuario(email='ent1@test.com', username='ent1', id_rol=rol_ent.id, activo=True)
        e.set_password('secret123')
        rol_adm = Rol.query.filter_by(nombre='admin').first()
        a2 = Usuario(email='segundo@test.com', username='segundo',
                     id_rol=rol_adm.id, activo=True)
        a2.set_password('secret123')
        plan = Plan.query.filter_by(tipo_plan='2_dias').first()
        m = Miembro(dni='31222001', nombre='Socia', apellido='Portal', estado='activo',
                    estado_membresia='activa', ficha_medica_completa=True, id_plan=plan.id)
        db.session.add(m)
        db.session.flush()
        rol_usu = Rol.query.filter_by(nombre='usuario').first()
        s = Usuario(email='socio@test.com', username='sociaportal', id_rol=rol_usu.id,
                    id_socix=m.id, activo=True)
        s.set_password('secret123')
        db.session.add_all([e, a2, s])
        db.session.commit()
        e_id, s_id = e.id, s.id

    # El admin principal ve la gestión de accesos
    r = admin_client.get('/admin/usuarios')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'Crear usuario de acceso' in html
    assert 'sec_socios' in html and 'sec_pagos' in html

    # Un admin NO principal no entra
    admin_client.get('/auth/logout')
    admin_client.post('/auth/login', data={'email': 'segundo@test.com',
                                           'password': 'secret123'})
    assert admin_client.get('/admin/usuarios').status_code == 403

    # Principal: otorga admin a un entrenador y se lo puede quitar
    admin_client.get('/auth/logout')
    admin_client.post('/auth/login', data={'email': 'admin@test.com',
                                           'password': 'admin1234'})
    r = admin_client.post(f'/admin/usuarios/{e_id}/rol', data={'rol': 'admin'},
                          follow_redirects=True)
    assert 'ahora tiene rol admin' in r.get_data(as_text=True)
    with app.app_context():
        assert Usuario.query.get(e_id).rol.nombre == 'admin'
    r = admin_client.post(f'/admin/usuarios/{e_id}/rol', data={'rol': 'entrenador'},
                          follow_redirects=True)
    assert 'ahora tiene rol entrenador' in r.get_data(as_text=True)

    # Nunca a un socio
    r = admin_client.post(f'/admin/usuarios/{s_id}/rol', data={'rol': 'admin'},
                           follow_redirects=True)
    assert 'cuenta de socio' in r.get_data(as_text=True)
    with app.app_context():
        assert Usuario.query.get(s_id).rol.nombre == 'usuario'

    # Permisos: al entrenador se le saca SOLO la sección "socios"
    # (las demás quedan en su default de rol: sin finanzas)
    r = admin_client.post(
        f'/admin/usuarios/{e_id}/permisos',
        data={f'sec_{s}': 'on' for s, _e, _i in SECCIONES
              if s not in ('socios', 'pagos', 'analitica')},
        follow_redirects=True)
    assert 'actualizados' in r.get_data(as_text=True)

    admin_client.get('/auth/logout')
    admin_client.post('/auth/login', data={'email': 'ent1@test.com',
                                           'password': 'secret123'})
    assert admin_client.get('/admin/dashboard').status_code == 200   # sigue teniendo panel
    assert admin_client.get('/admin/miembros').status_code == 403   # sección revocada
    assert admin_client.get('/admin/pagos').status_code == 403       # finanzas: default entrenador
    assert admin_client.get('/admin/usuarios').status_code == 403    # solo principal
    assert admin_client.get('/actividades/').status_code == 200      # sin cambios

    # Se le devuelve la sección "socios"
    admin_client.get('/auth/logout')
    admin_client.post('/auth/login', data={'email': 'admin@test.com',
                                           'password': 'admin1234'})
    todos = {f'sec_{seccion}': 'on' for seccion, _e, _i in SECCIONES
             if seccion not in ('pagos', 'analitica')}
    admin_client.post(f'/admin/usuarios/{e_id}/permisos', data=todos, follow_redirects=True)
    admin_client.get('/auth/logout')
    admin_client.post('/auth/login', data={'email': 'ent1@test.com',
                                           'password': 'secret123'})
    assert admin_client.get('/admin/miembros').status_code == 200
