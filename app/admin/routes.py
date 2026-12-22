import csv
import io
import secrets
import string
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from sqlalchemy import extract, func

from app.extensions import db
from app.models import (
    ActividadGrupal,
    Entrenador,
    Familia,
    Horario,
    Miembro,
    MiembroActividadGrupal,
    Pago,
    PagoDetalle,
    Plan,
    RecordatorioVencimiento,
    Rol,
    Rutina,
    RutinaDia,
    RutinaEjercicio,
    Semana,
    Usuario,
    UsuarioSeccion,
    generar_username,
)
from app.pagos import services as pagos_services
from app.utils.email import enviar_credenciales_socio
from app.utils.pdf import generar_pdf_planilla_vacia
from app.utils.permisos import SECCIONES

admin_bp = Blueprint('admin', __name__)

TIPOS_PLAN = ('2_dias', '3_dias', 'completo')
ORIENTACIONES = ('rutina', 'grupal', 'mixto')


def _generar_password_temporal(longitud=10):
    alfabeto = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alfabeto) for _ in range(longitud))


@admin_bp.before_request
def require_admin():
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))
    if not current_user.is_staff():
        abort(403)
    # Finanzas: solo admin
    if request.endpoint and request.endpoint.startswith('admin.') and \
       any(k in request.endpoint for k in ('pagos', 'finanzas', 'export_pagos')):
        if not current_user.puede_ver_finanzas():
            abort(403)


DIAS_SEMANA = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']


def _proximas_actividades(limite=5):
    """Devuelve las próximas clases grupales (fecha y hora de inicio) activas."""
    hoy = datetime.now()
    resultado = []
    for h in Horario.query.filter_by(activa=True).all():
        if h.dia_semana not in DIAS_SEMANA:
            continue
        idx = DIAS_SEMANA.index(h.dia_semana)
        dias = (idx - hoy.weekday()) % 7
        inicio = datetime.combine((hoy + timedelta(days=dias)).date(), h.hora_inicio)
        if inicio <= hoy:
            inicio += timedelta(days=7)
        resultado.append((inicio, h))
    resultado.sort(key=lambda x: x[0])
    return resultado[:limite]


@admin_bp.route('/dashboard')
def dashboard():
    hoy = datetime.now()
    total_socios = Miembro.query.count()
    activos = Miembro.query.filter_by(estado_membresia='activa').count()
    primer_dia_mes = hoy.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    nuevos_mes = (Miembro.query
                  .filter(Miembro.fecha_inicio.isnot(None), Miembro.fecha_inicio >= primer_dia_mes.date())
                  .count())
    rutinas_completas = (Rutina.query
                         .filter_by(estado='completa', activa=True, es_template=False)
                         .order_by(Rutina.fecha_completada.desc())
                         .all())
    con_rutina_activa = {r.id_socix for r in Rutina.query
                         .filter(Rutina.id_socix.isnot(None), Rutina.activa.is_(True)).all()}
    pendientes_rutina = [m for m in Miembro.query.all()
                         if m.puede_rutina() and m.id not in con_rutina_activa]
    cumple_hoy = [m for m in Miembro.query.filter(Miembro.fecha_nacimiento.isnot(None)).all()
                  if m.cumple_hoy()]
    cumple_mes = sorted(
        [m for m in Miembro.query.filter(Miembro.fecha_nacimiento.isnot(None)).all()
         if m.fecha_nacimiento.month == hoy.month and not m.cumple_hoy()],
        key=lambda m: m.fecha_nacimiento.day)
    recordatorios = (RecordatorioVencimiento.query
                     .filter_by(anio=hoy.year, mes=hoy.month)
                     .order_by(RecordatorioVencimiento.fecha_envio.desc())
                     .all())
    return render_template(
        'admin/dashboard.html',
        total_socios=total_socios,
        activos=activos,
        nuevos_mes=nuevos_mes,
        rutinas_completas=rutinas_completas,
        pendientes_rutina=pendientes_rutina,
        cumple_hoy=cumple_hoy,
        cumple_mes=cumple_mes,
        proximas_actividades=_proximas_actividades(),
        recordatorios=recordatorios,
    )


@admin_bp.route('/miembros')
def miembros():
    miembros = Miembro.query.order_by(Miembro.apellido, Miembro.nombre).all()
    return render_template('admin/miembros.html', miembros=miembros)


def _planes_para_form(excluir_familiar=True):
    q = Plan.query.filter_by(activo=True)
    if excluir_familiar:
        q = q.filter(Plan.tipo_plan != 'familiar')
    return q.order_by(Plan.nombre).all()


@admin_bp.route('/miembros/nuevo', methods=['GET', 'POST'])
def nuevo_miembro():
    planes = _planes_para_form()
    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        apellido = request.form.get('apellido', '').strip()
        m = Miembro(
            dni=request.form.get('dni') or None,
            nombre=nombre,
            apellido=apellido,
            nombre_mostrar=request.form.get('nombre_mostrar', '').strip() or f'{nombre} {apellido}'.strip(),
            email=request.form.get('email'),
            id_plan=request.form.get('plan_id') or None,
            estado_membresia=request.form.get('estado_membresia', 'activa'),
            notas=request.form.get('notas'),
        )
        _aplicar_fechas_form(m, request.form)
        if not m.fecha_inicio:
            m.fecha_inicio = date.today()
        _aplicar_apto_fisico(m, request.form)
        m.aplicar_regla_exclusion()
        db.session.add(m)
        db.session.commit()
        if request.form.get('crear_acceso') == 'on':
            _invitar_socio(m)
        flash('Socio creado', 'success')
        return redirect(url_for('admin.miembros'))
    return render_template('admin/miembro_form.html', miembro=None, planes=planes)


@admin_bp.route('/miembros/<int:miembro_id>/editar', methods=['GET', 'POST'])
def editar_miembro(miembro_id):
    m = Miembro.query.get_or_404(miembro_id)
    planes = _planes_para_form()
    # El responsable de pago familiar conserva su plan familiar en el combo.
    if m.plan and m.plan.es_familiar() and m.plan not in planes:
        planes.append(m.plan)
    if request.method == 'POST':
        m.dni = request.form.get('dni') or None
        m.nombre = request.form.get('nombre', m.nombre).strip()
        m.apellido = request.form.get('apellido', m.apellido).strip()
        # nombre_mostrar lo define el SOLO el socio desde su perfil.
        m.email = request.form.get('email')
        # El plan del responsable familiar lo gestiona la familia, no el form.
        if not (m.es_responsable_pago and m.familia):
            m.id_plan = request.form.get('plan_id') or None
        m.estado_membresia = request.form.get('estado_membresia', m.estado_membresia)
        m.notas = request.form.get('notas')
        _aplicar_fechas_form(m, request.form)
        _aplicar_apto_fisico(m, request.form)
        m.aplicar_regla_exclusion()
        db.session.commit()
        _sincronizar_email_usuario(m)
        if not m.usuario and request.form.get('crear_acceso') == 'on':
            _invitar_socio(m)
        flash('Socio actualizado', 'success')
        return redirect(url_for('admin.miembros'))
    return render_template('admin/miembro_form.html', miembro=m, planes=planes)


def _aplicar_apto_fisico(m, form):
    """El apto físico y su vigencia los gestiona la administración."""
    m.apto_fisico = form.get('apto_fisico') == 'on'
    val = form.get('fecha_apto_fisico')
    if val:
        try:
            m.fecha_apto_fisico = date.fromisoformat(val)
        except ValueError:
            pass


def _aplicar_fechas_form(m, form):
    for campo in ('fecha_nacimiento', 'fecha_inicio', 'fecha_vencimiento',
                  'fecha_inicio_membresia', 'fecha_vencimiento_membresia'):
        val = form.get(campo)
        if val:
            try:
                setattr(m, campo, date.fromisoformat(val))
            except ValueError:
                pass


def _sincronizar_email_usuario(m):
    """Si el socio cambio de correo, actualiza el usuario del portal."""
    u = m.usuario
    email = (m.email or '').strip().lower()
    if not u or not email or u.email == email:
        return
    if Usuario.query.filter(Usuario.email == email, Usuario.id != u.id).first():
        flash(f'No se actualizó el acceso: ya existe un usuario con {email}.', 'warning')
        return
    u.email = email
    # Regenerar username a partir de nombre/apellido si el actual es el email viejo
    if u.username == u.email or '@' in (u.username or ''):
        u.username = generar_username(m.nombre, m.apellido)
    db.session.commit()


def _crear_usuario_socio(m):
    """Crea el usuario del portal (sin enviar correo). Devuelve (usuario, password, error)."""
    email = (m.email or '').strip().lower()
    if not email:
        return None, None, None
    if m.usuario:
        return m.usuario, None, None
    if Usuario.query.filter_by(email=email).first():
        return None, None, f'Ya existe un usuario con el correo {email}.'
    rol = Rol.query.filter_by(nombre='usuario').first()
    if not rol:
        return None, None, 'No existe el rol "usuario" (ejecutá el seed).'
    password = _generar_password_temporal()
    username = generar_username(m.nombre, m.apellido)
    # Evitar duplicados
    base = username
    n = 1
    while Usuario.query.filter_by(username=username).first():
        n += 1
        username = f'{base}{n}'
    u = Usuario(email=email, username=username, id_rol=rol.id, id_socix=m.id,
                activo=True, debe_cambiar_password=True)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return u, password, None


def _invitar_socio(m):
    """Crea (si hace falta) el acceso del socio y envia las credenciales por correo."""
    if not (m.email or '').strip():
        flash('El socio no tiene correo cargado: no se enviaron credenciales.', 'warning')
        return
    u, password, error = _crear_usuario_socio(m)
    if error:
        flash(error, 'warning')
        return
    enviado = enviar_credenciales_socio(u, password)
    if enviado:
        flash(f'Credenciales enviadas a {u.email}.', 'success')
    else:
        flash(f'No se pudo enviar el correo. Credenciales: {u.email} / {password}', 'warning')


@admin_bp.route('/miembros/<int:miembro_id>/actividades', methods=['POST'])
def inscribir_actividad(miembro_id):
    m = Miembro.query.get_or_404(miembro_id)
    actividad_id = request.form.get('actividad_id')
    if actividad_id:
        act = ActividadGrupal.query.get_or_404(int(actividad_id))
        if not m.puede_inscribirse_actividades():
            flash('Plan excluyente: este socio debe elegir "Actividades grupales" en su plan '
                  '(o tener plan completo) para poder inscribirlo.', 'warning')
            return redirect(url_for('admin.editar_miembro', miembro_id=m.id))
        existe = MiembroActividadGrupal.query.filter_by(
            id_socix=m.id, id_actividad_grupal=act.id, activa=True).first()
        if not existe:
            db.session.add(MiembroActividadGrupal(id_socix=m.id, id_actividad_grupal=act.id, activa=True))
            m.tiene_actividades_grupales = True
            m.aplicar_regla_exclusion()
            db.session.commit()
            flash('Actividad asignada', 'success')
    return redirect(url_for('admin.editar_miembro', miembro_id=m.id))


@admin_bp.route('/miembros/<int:miembro_id>/export/vacia')
def export_planilla_vacia(miembro_id):
    m = Miembro.query.get_or_404(miembro_id)
    dias = list(range(1, (m.plan.dias_rutina if m.plan else 3) + 1))
    pdf = generar_pdf_planilla_vacia(miembro=m, dias=dias)
    return send_file(pdf, mimetype='application/pdf', as_attachment=True,
                     download_name=f'planilla_vacia_{m.id}.pdf')


@admin_bp.route('/miembros/<int:miembro_id>/invitar', methods=['POST'])
def invitar_miembro(miembro_id):
    m = Miembro.query.get_or_404(miembro_id)
    if not (m.email or '').strip():
        flash('El socio no tiene correo cargado.', 'danger')
        return redirect(url_for('admin.editar_miembro', miembro_id=m.id))
    u = m.usuario
    if u is None:
        _invitar_socio(m)
    else:
        password = _generar_password_temporal()
        u.set_password(password)
        u.debe_cambiar_password = True
        db.session.commit()
        if enviar_credenciales_socio(u, password):
            flash(f'Credenciales reenviadas a {u.email}.', 'success')
        else:
            flash(f'No se pudo enviar el correo. Credenciales: {u.email} / {password}', 'warning')
    return redirect(url_for('admin.editar_miembro', miembro_id=m.id))


@admin_bp.route('/pagos', methods=['GET'])
def pagos():
    # Filtros
    q = request.args.get('q', '').strip()
    mes = request.args.get('mes', '').strip()      # YYYY-MM
    metodo = request.args.get('metodo', '').strip()
    estado = request.args.get('estado', '').strip()

    query = Pago.query
    if q:
        query = query.join(Miembro, Pago.id_socix == Miembro.id).filter(
            db.or_(
                Miembro.nombre.ilike(f'%{q}%'),
                Miembro.apellido.ilike(f'%{q}%'),
                Miembro.dni.ilike(f'%{q}%'),
            ))
    if mes:
        query = query.filter(Pago.periodo == mes)
    if metodo:
        query = query.filter(Pago.metodo == metodo)
    if estado:
        query = query.filter(Pago.estado == estado)
    pagos_lista = query.order_by(Pago.fecha_pago.desc(), Pago.id.desc()).limit(200).all()

    # Resumen del mes (o del filtro)
    resumen_query = Pago.query.filter(Pago.estado == 'aprobado')
    if mes:
        resumen_query = resumen_query.filter(Pago.periodo == mes)
    else:
        mes_actual = date.today().strftime('%Y-%m')
        resumen_query = resumen_query.filter(Pago.periodo == mes_actual)
    pagos_mes = resumen_query.all()
    total_mes = sum(p.monto for p in pagos_mes)
    por_metodo = {}
    for p in pagos_mes:
        por_metodo[p.metodo] = por_metodo.get(p.metodo, Decimal('0')) + p.monto

    # Deudores: membresía vencida o por vencer (próximos 7 días)
    hoy = date.today()
    limite = hoy + timedelta(days=7)
    deudores = (Miembro.query
                .filter(Miembro.estado == 'activo',
                        db.or_(Miembro.fecha_vencimiento_membresia.is_(None),
                               Miembro.fecha_vencimiento_membresia < hoy))
                .order_by(Miembro.apellido, Miembro.nombre)
                .all())
    por_vencer = (Miembro.query
                  .filter(Miembro.estado == 'activo',
                          Miembro.estado_membresia == 'activa',
                          Miembro.fecha_vencimiento_membresia >= hoy,
                          Miembro.fecha_vencimiento_membresia <= limite)
                  .order_by(Miembro.fecha_vencimiento_membresia)
                  .all())

    # Socios para el form de cobro
    socios = (Miembro.query.filter_by(estado='activo')
              .order_by(Miembro.apellido, Miembro.nombre).all())

    # Cobro precargado: el botón "Cobrar" (?cargar=<id>) trae el socio y el
    # monto sugerido (plan + recargo/descuento según la fecha) al form.
    cargar_id = request.args.get('cargar', type=int)
    socio_pre = Miembro.query.get(cargar_id) if cargar_id else None
    monto_sugerido = None
    if socio_pre:
        if socio_pre.es_de_familia() and socio_pre.familia:
            monto_sugerido, _ = pagos_services.cuota_familia(socio_pre.familia)
        else:
            monto_sugerido, _ = pagos_services.cuota_solo(socio_pre)

    return render_template('admin/pagos.html',
                           pagos=pagos_lista,
                           total_mes=total_mes,
                           por_metodo=por_metodo,
                           deudores=deudores,
                           por_vencer=por_vencer,
                           socio_pre=socio_pre,
                           monto_sugerido=monto_sugerido,
                           socios=socios,
                           filtros={'q': q, 'mes': mes, 'metodo': metodo, 'estado': estado},
                           hoy=hoy)


@admin_bp.route('/pagos/nuevo', methods=['POST'])
def nuevo_pago():
    socio_id = request.form.get('socio_id', type=int)
    m = Miembro.query.get_or_404(socio_id)
    metodo = request.form.get('metodo', 'efectivo')
    periodo = request.form.get('periodo') or date.today().strftime('%Y-%m')
    observaciones = request.form.get('observaciones', '').strip()
    forzar = request.form.get('forzar') == '1'

    if not m.plan:
        flash(f'{m.nombre_completo()} no tiene plan asignado.', 'warning')
        return redirect(url_for('admin.pagos'))

    # Detectar duplicado (mismo socio + período + aprobado)
    duplicado = (Pago.query
                 .join(PagoDetalle, PagoDetalle.id_pago == Pago.id)
                 .filter(PagoDetalle.id_socix == m.id,
                         Pago.periodo == periodo,
                         Pago.estado == 'aprobado')
                 .first())
    if duplicado and not forzar:
        flash(f'Ya existe un pago aprobado para {m.nombre_completo()} en {periodo}. '
              f'Marca "forzar" si es correcto.', 'warning')
        return redirect(url_for('admin.pagos') + f'?mes={periodo}')

    # Calcular cuota
    if m.es_de_familia() and m.familia:
        total, lineas = pagos_services.cuota_familia(m.familia)
        concepto = f'Cuota familiar {periodo}'
    else:
        total, lineas = pagos_services.cuota_solo(m)
        concepto = f'Cuota {periodo}'

    # Monto personalizado (descuento/recargo del momento): se valida y pisa el
    # total del pago; los detalles conservan el desglose por plan (sirven para
    # saber a quién se extendió la membresía).
    monto_form = request.form.get('monto', '').strip()
    monto_custom = None
    if monto_form:
        try:
            monto_custom = Decimal(monto_form)
        except InvalidOperation:
            monto_custom = None
        if monto_custom is None or monto_custom < 0:
            flash('Monto inválido.', 'danger')
            return redirect(url_for('admin.pagos'))

    pago = pagos_services.crear_pago_desde_lineas(
        m, lineas, metodo=metodo, concepto=concepto,
        observaciones=observaciones or None,
        id_usuario=current_user.id, periodo=periodo,
    )
    if monto_custom is not None:
        pago.monto = monto_custom
        db.session.commit()
    pagos_services.aplicar_pago_aprobado(pago)
    flash(f'Pago de ${pago.monto} registrado para {m.nombre_completo()} ({periodo}).', 'success')
    return redirect(url_for('admin.pagos') + f'?mes={periodo}')


@admin_bp.route('/pagos/<int:pago_id>/anular', methods=['POST'])
def anular_pago(pago_id):
    pago = Pago.query.get_or_404(pago_id)
    pagos_services.anular_pago(pago)
    flash(f'Pago #{pago.id} anulado.', 'info')
    return redirect(url_for('admin.pagos'))


@admin_bp.route('/pagos/export')
def export_pagos_csv():
    mes = request.args.get('mes', '').strip() or date.today().strftime('%Y-%m')
    pagos_lista = (Pago.query
                   .filter(Pago.periodo == mes)
                   .order_by(Pago.fecha_pago.desc())
                   .all())
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Fecha', 'Socio', 'Monto', 'Método', 'Período', 'Estado', 'Concepto'])
    for p in pagos_lista:
        writer.writerow([
            p.id, p.fecha_pago.isoformat(),
            p.miembro.nombre_completo() if p.miembro else '',
            f'{p.monto:.2f}', p.metodo, p.periodo or '', p.estado, p.concepto or '',
        ])
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=pagos_{mes}.csv'},
    )


MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun',
                'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
ESTADOS_RUTINA_ANALITICA = [('asignada', 'Asignadas'),
                            ('en_proceso', 'En proceso'),
                            ('completa', 'Completadas')]
METODOS_ANALITICA = ['efectivo', 'mercadopago', 'transferencia', 'tarjeta', 'otro']


def _ultimos_meses(cantidad=12, hasta=None):
    """[(anio, mes)] de los últimos N meses en orden ascendente."""
    hasta = hasta or date.today()
    meses = []
    y, m = hasta.year, hasta.month
    for _ in range(cantidad):
        meses.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    meses.reverse()
    return meses


def _clave_mes(anio, mes):
    return f'{int(anio):04d}-{int(mes):02d}'


def _etiqueta_mes(anio, mes):
    anio, mes = int(anio), int(mes)
    return f'{MESES_CORTOS[mes - 1]} {str(anio)[2:]}'


@admin_bp.route('/analitica')
def analitica():
    """Tablero analítico: flujo de socios, actividades, rutinas e ingresos."""
    if not current_user.puede_acceder('analitica'):
        abort(403)

    hoy = date.today()
    meses = _ultimos_meses(12)
    desde = date(meses[0][0], meses[0][1], 1)
    claves = [_clave_mes(y, m) for y, m in meses]
    etiquetas = [_etiqueta_mes(y, m) for y, m in meses]
    anio_act, mes_act = hoy.year, hoy.month
    anio_ant, mes_ant = ((anio_act - 1, 12) if mes_act == 1 else (anio_act, mes_act - 1))

    # ---------------- Socios ----------------
    activos_q = Miembro.query.filter(Miembro.estado == 'activo')
    socios_activos = activos_q.count()
    es_vencida = db.or_(
        Miembro.estado_membresia == 'vencida',
        db.and_(Miembro.fecha_vencimiento_membresia.isnot(None),
                Miembro.fecha_vencimiento_membresia < hoy))
    vencidos = activos_q.filter(es_vencida).count()
    al_dia = activos_q.filter(~es_vencida).count()
    altas_mes = (Miembro.query
                 .filter(Miembro.fecha_inicio >= date(anio_act, mes_act, 1))
                 .count())

    altas_rows = (db.session.query(
                      extract('year', Miembro.fecha_inicio),
                      extract('month', Miembro.fecha_inicio),
                      func.count(Miembro.id))
                  .filter(Miembro.fecha_inicio >= desde)
                  .group_by(extract('year', Miembro.fecha_inicio),
                            extract('month', Miembro.fecha_inicio))
                  .all())
    altas_map = {_clave_mes(y, m): int(c) for y, m, c in altas_rows}
    altas_serie = [altas_map.get(k, 0) for k in claves]

    socios_por_plan_rows = (db.session.query(Plan.nombre, func.count(Miembro.id))
                            .join(Miembro, Miembro.id_plan == Plan.id)
                            .filter(Miembro.estado == 'activo')
                            .group_by(Plan.nombre)
                            .order_by(func.count(Miembro.id).desc())
                            .all())
    plan_labels = [n for n, _ in socios_por_plan_rows]
    plan_valores = [int(c) for _, c in socios_por_plan_rows]

    # ---------------- Actividades ----------------
    inscripciones_rows = (db.session.query(ActividadGrupal.nombre,
                                           func.count(MiembroActividadGrupal.id))
                          .join(MiembroActividadGrupal,
                                MiembroActividadGrupal.id_actividad_grupal == ActividadGrupal.id)
                          .join(Miembro, Miembro.id == MiembroActividadGrupal.id_socix)
                          .filter(MiembroActividadGrupal.activa.is_(True),
                                  Miembro.estado == 'activo')
                          .group_by(ActividadGrupal.nombre)
                          .order_by(func.count(MiembroActividadGrupal.id).desc())
                          .limit(10)
                          .all())
    act_labels = [n for n, _ in inscripciones_rows]
    act_valores = [int(c) for _, c in inscripciones_rows]
    inscripciones_total = sum(act_valores)
    orientacion_grupal = Miembro.query.filter(
        Miembro.estado == 'activo',
        Miembro.plan_orientacion_elegida == 'grupal').count()

    # ---------------- Rutinas (no plantillas) ----------------
    rutinas_estado_rows = (db.session.query(Rutina.estado, func.count(Rutina.id))
                           .filter(Rutina.es_template.is_(False))
                           .group_by(Rutina.estado)
                           .all())
    estado_map = {e: int(c) for e, c in rutinas_estado_rows}
    rut_labels = [lbl for est, lbl in ESTADOS_RUTINA_ANALITICA if estado_map.get(est)]
    rut_valores = [estado_map[est] for est, lbl in ESTADOS_RUTINA_ANALITICA
                   if estado_map.get(est)]

    def _serie_fechas(columna, filtros_extra):
        filas = (db.session.query(
                     extract('year', columna), extract('month', columna),
                     func.count(Rutina.id))
                 .filter(*filtros_extra, columna >= desde, columna.isnot(None))
                 .group_by(extract('year', columna), extract('month', columna))
                 .all())
        mapa = {_clave_mes(y, m): int(c) for y, m, c in filas}
        return [mapa.get(k, 0) for k in claves]

    rutinas_creadas = _serie_fechas(Rutina.fecha_creacion,
                                    [Rutina.es_template.is_(False)])
    rutinas_completadas = _serie_fechas(Rutina.fecha_completada,
                                        [Rutina.es_template.is_(False)])

    # ---------------- Ingresos ----------------
    def _ingresos_mes(anio, mes):
        total = db.session.query(func.coalesce(func.sum(Pago.monto), 0)) \
            .filter(Pago.estado == 'aprobado',
                    extract('year', Pago.fecha_pago) == anio,
                    extract('month', Pago.fecha_pago) == mes) \
            .scalar()
        return float(total or 0)

    ingresos_rows = (db.session.query(
                         extract('year', Pago.fecha_pago),
                         extract('month', Pago.fecha_pago),
                         func.sum(Pago.monto), func.count(Pago.id))
                     .filter(Pago.estado == 'aprobado', Pago.fecha_pago >= desde)
                     .group_by(extract('year', Pago.fecha_pago),
                               extract('month', Pago.fecha_pago))
                     .all())
    ingresos_map = {_clave_mes(y, m): float(t or 0) for y, m, t, _ in ingresos_rows}
    pagos_map = {_clave_mes(y, m): int(c) for y, m, _, c in ingresos_rows}
    ingresos_serie = [round(ingresos_map.get(k, 0), 2) for k in claves]
    pagos_serie = [pagos_map.get(k, 0) for k in claves]

    metodo_rows = (db.session.query(
                       extract('year', Pago.fecha_pago),
                       extract('month', Pago.fecha_pago),
                       Pago.metodo, func.sum(Pago.monto))
                   .filter(Pago.estado == 'aprobado', Pago.fecha_pago >= desde)
                   .group_by(extract('year', Pago.fecha_pago),
                             extract('month', Pago.fecha_pago), Pago.metodo)
                   .all())
    por_metodo_mes = {}
    for y, m, met, t in metodo_rows:
        por_metodo_mes.setdefault(_clave_mes(y, m), {})[met or 'otro'] = round(float(t or 0), 2)

    tabla_meses = []
    for k, etiq in zip(claves, etiquetas, strict=True):
        por_met = por_metodo_mes.get(k, {})
        fila = {
            'mes': etiq,
            'pagos': pagos_map.get(k, 0),
            'total': round(ingresos_map.get(k, 0), 2),
        }
        for met in METODOS_ANALITICA:
            fila[met] = round(por_met.get(met, 0), 2)
        tabla_meses.append(fila)

    metodos_rows = (db.session.query(Pago.metodo, func.sum(Pago.monto))
                    .filter(Pago.estado == 'aprobado', Pago.fecha_pago >= desde)
                    .group_by(Pago.metodo)
                    .order_by(func.sum(Pago.monto).desc())
                    .all())
    metodos_labels = [m or 'otro' for m, _ in metodos_rows]
    metodos_valores = [round(float(t or 0), 2) for _, t in metodos_rows]

    ingresos_act = _ingresos_mes(anio_act, mes_act)
    ingresos_ant = _ingresos_mes(anio_ant, mes_ant)
    variacion = (round((ingresos_act - ingresos_ant) / ingresos_ant * 100, 1)
                 if ingresos_ant else None)
    ingresos_12m = round(sum(ingresos_serie), 2)
    pagos_12m = sum(pagos_serie)
    ticket = round(ingresos_12m / pagos_12m, 2) if pagos_12m else 0

    datos = {
        'etiquetas': etiquetas,
        'altas': altas_serie,
        'planes': {'labels': plan_labels, 'valores': plan_valores},
        'actividades': {'labels': act_labels, 'valores': act_valores},
        'rutinas_estados': {'labels': rut_labels, 'valores': rut_valores},
        'rutinas_creadas': rutinas_creadas,
        'rutinas_completadas': rutinas_completadas,
        'ingresos_mes': ingresos_serie,
        'pagos_mes': pagos_serie,
        'metodos': {'labels': metodos_labels, 'valores': metodos_valores},
        'tabla': tabla_meses,
        'metodos_columnas': METODOS_ANALITICA,
    }

    kpis = {
        'socios_activos': socios_activos,
        'altas_mes': altas_mes,
        'al_dia': al_dia,
        'vencidos': vencidos,
        'inscripciones': inscripciones_total,
        'orientacion_grupal': orientacion_grupal,
        'rutinas_activas': estado_map.get('asignada', 0) + estado_map.get('en_proceso', 0),
        'rutinas_completadas': estado_map.get('completa', 0),
        'ingresos_mes': round(ingresos_act, 2),
        'variacion': variacion,
        'ingresos_12m': ingresos_12m,
        'pagos_12m': pagos_12m,
        'ticket': ticket,
        'mes_label': _etiqueta_mes(anio_act, mes_act),
    }

    return render_template('admin/analitica.html', datos=datos, kpis=kpis)


@admin_bp.route('/familias')
def familias():
    """Listado de familias: responsable, miembros, planes y cuota actual."""
    from app.pagos import services as pagos_services

    familias_lista = Familia.query.order_by(Familia.nombre).all()
    filas = []
    for f in familias_lista:
        total, _ = pagos_services.cuota_familia(f)
        filas.append({
            'familia': f,
            'responsable': f.responsable,
            'miembros': [m for m in f.miembros
                         if m.id != (f.id_responsable or -1)],
            'monto': total,
        })
    return render_template('admin/familias.html', familias=filas)


@admin_bp.route('/planes')
def planes():
    planes = Plan.query.order_by(Plan.tipo_plan, Plan.nombre).all()
    return render_template('admin/planes.html', planes=planes)


@admin_bp.route('/planes/nuevo', methods=['GET', 'POST'])
def nuevo_plan():
    if request.method == 'POST':
        plan = Plan()
        error = _plan_desde_form(plan)
        if error:
            flash(error, 'danger')
        else:
            db.session.add(plan)
            db.session.commit()
            flash('Plan creado', 'success')
            return redirect(url_for('admin.planes'))
    return render_template('admin/plan_form.html', plan=None)


@admin_bp.route('/planes/<int:plan_id>/editar', methods=['GET', 'POST'])
def editar_plan(plan_id):
    plan = Plan.query.get_or_404(plan_id)
    if request.method == 'POST':
        error = _plan_desde_form(plan)
        if error:
            flash(error, 'danger')
        else:
            db.session.commit()
            flash('Plan actualizado', 'success')
            return redirect(url_for('admin.planes'))
    return render_template('admin/plan_form.html', plan=plan)


@admin_bp.route('/planes/<int:plan_id>/eliminar', methods=['POST'])
def eliminar_plan(plan_id):
    plan = Plan.query.get_or_404(plan_id)
    if plan.miembros:
        flash('No se puede eliminar: hay socios con este plan. Desactivalo.', 'danger')
    else:
        db.session.delete(plan)
        db.session.commit()
        flash('Plan eliminado', 'info')
    return redirect(url_for('admin.planes'))


def _plan_desde_form(plan):
    """Vuelca el formulario en el plan. Devuelve None si es valido o el error."""
    nombre = (request.form.get('nombre') or '').strip()
    tipo = request.form.get('tipo_plan')
    if not nombre:
        return 'El nombre es obligatorio.'
    if tipo not in TIPOS_PLAN:
        return 'Tipo de plan inválido.'
    try:
        dias = int(request.form.get('dias_rutina') or 0)
        duracion = int(request.form.get('duracion_dias') or 0)
        precio = Decimal(request.form.get('precio') or 0)
    except (ValueError, InvalidOperation):
        return 'Revisá los valores numéricos (días, duración y precio).'

    if tipo == 'completo':
        permite_mezclar = True
        orientacion = 'mixto'
    else:
        permite_mezclar = False
        orientacion = request.form.get('orientacion')
        if orientacion not in ('rutina', 'grupal'):
            orientacion = 'rutina'

    plan.nombre = nombre
    plan.tipo_plan = tipo
    plan.dias_rutina = dias
    plan.duracion_dias = duracion
    plan.precio = precio
    plan.permite_mezclar = permite_mezclar
    plan.orientacion = orientacion
    plan.descripcion = request.form.get('descripcion')
    plan.activo = request.form.get('activo') == 'on'
    return None


# ----------------------------- Entrenadores -----------------------------

ESPECIALIDADES_SUGERIDAS = ('Boxeo', 'Zumba', 'Crossfit', 'Funcional', 'Musculación',
                            'Spinning', 'Yoga', 'Pilates', 'Localizada')


def _entrenador_desde_form(e):
    nombre = (request.form.get('nombre') or '').strip()
    apellido = (request.form.get('apellido') or '').strip()
    if not nombre or not apellido:
        return 'Nombre y apellido son obligatorios.'
    e.nombre = nombre
    e.apellido = apellido
    e.dni = (request.form.get('dni') or '').strip() or None
    e.telefono = request.form.get('telefono')
    e.email = request.form.get('email')
    e.especialidad = request.form.get('especialidad')
    e.notas = request.form.get('notas')
    e.activo = request.form.get('activo') == 'on'
    return None


@admin_bp.route('/entrenadores')
def entrenadores():
    lista = Entrenador.query.order_by(Entrenador.apellido, Entrenador.nombre).all()
    return render_template('admin/entrenadores.html', entrenadores=lista)


@admin_bp.route('/entrenadores/nuevo', methods=['GET', 'POST'])
def nuevo_entrenador():
    if request.method == 'POST':
        e = Entrenador()
        error = _entrenador_desde_form(e)
        if error:
            flash(error, 'danger')
        else:
            db.session.add(e)
            db.session.flush()
            _actividades_a_cargo(e)
            db.session.commit()
            flash('Entrenador creado', 'success')
            return redirect(url_for('admin.entrenadores'))
    return render_template('admin/entrenador_form.html', entrenador=None,
                           especialidades=_sugerencias_especialidad(),
                           actividades=_lista_actividades())


@admin_bp.route('/entrenadores/<int:entrenador_id>/editar', methods=['GET', 'POST'])
def editar_entrenador(entrenador_id):
    e = Entrenador.query.get_or_404(entrenador_id)
    if request.method == 'POST':
        error = _entrenador_desde_form(e)
        if error:
            flash(error, 'danger')
        else:
            _actividades_a_cargo(e)
            db.session.commit()
            flash('Entrenador actualizado', 'success')
            return redirect(url_for('admin.entrenadores'))
    return render_template('admin/entrenador_form.html', entrenador=e,
                           especialidades=_sugerencias_especialidad(),
                           actividades=_lista_actividades())


@admin_bp.route('/entrenadores/<int:entrenador_id>/eliminar', methods=['POST'])
def eliminar_entrenador(entrenador_id):
    e = Entrenador.query.get_or_404(entrenador_id)
    db.session.delete(e)
    db.session.commit()
    flash('Entrenador eliminado', 'info')
    return redirect(url_for('admin.entrenadores'))


def _actividades_a_cargo(e):
    """Marca/quita actividades según los checks del formulario del entrenador."""
    seleccionadas = set()
    for valor in request.form.getlist('actividades'):
        try:
            seleccionadas.add(int(valor))
        except (TypeError, ValueError):
            continue
    for a in ActividadGrupal.query.filter_by(activa=True).all():
        if a.id in seleccionadas:
            a.id_entrenador = e.id
        elif a.id_entrenador == e.id:
            a.id_entrenador = None


def _lista_actividades():
    return ActividadGrupal.query.filter_by(activa=True).order_by(ActividadGrupal.nombre).all()


def _sugerencias_especialidad():
    existentes = {e.especialidad for e in Entrenador.query.all() if e.especialidad}
    return sorted(existentes | set(ESPECIALIDADES_SUGERIDAS))


# ----------------------------- Rutinas por socio -----------------------------

def _int_or_none(valor):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def _clonar_semana(re):
    """Copia la semana 1 (valores base cargados por el entrenador) de un ejercicio."""
    origen = re.semana_1
    if not origen:
        return None
    return Semana(peso=origen.peso, series=origen.series, repeticiones=origen.repeticiones)


def _clonar_ejercicio(re, nueva, day_id):
    copia = RutinaEjercicio(
        id_rutina=nueva.id,
        id_rutina_dia=day_id,
        id_ejercicio=re.id_ejercicio,
        orden=re.orden,
        descanso=re.descanso,
        es_precalentamiento=re.es_precalentamiento,
        es_sosten=re.es_sosten,
        notas=re.notas,
    )
    sem = _clonar_semana(re)
    if sem:
        copia.semana_1 = sem
    return copia


def _clonar_rutina_para_miembro(template, miembro):
    """Copia una plantilla como rutina de un socio, precargando la semana 1."""
    mes, numero = miembro.proxima_clave_rutina()
    nueva = Rutina(
        mes=mes,
        numero=numero,
        dias_totales=template.dias_totales,
        tipo=template.tipo,
        objetivo=template.objetivo,
        observaciones=template.observaciones,
        id_usuario_creador=current_user.id,
        activa=True,
        es_template=False,
        permitir_exportar_pdf=template.permitir_exportar_pdf,
        id_socix=miembro.id,
        estado='asignada',
    )
    db.session.add(nueva)
    db.session.flush()
    for dia in template.dias:
        nuevo_dia = RutinaDia(id_rutina=nueva.id, numero_dia=dia.numero_dia,
                              nombre_dia=dia.nombre_dia, orden=dia.orden)
        db.session.add(nuevo_dia)
        db.session.flush()
        for re in dia.ejercicios:
            db.session.add(_clonar_ejercicio(re, nueva, nuevo_dia.id))
    for re in template.precalentamientos + template.sostenes:
        db.session.add(_clonar_ejercicio(re, nueva, None))
    return nueva


@admin_bp.route('/miembros/<int:miembro_id>/rutinas/asignar', methods=['POST'])
def asignar_rutina(miembro_id):
    m = Miembro.query.get_or_404(miembro_id)
    if m.bloqueado_para_rutina:
        flash('Plan excluyente: este socio eligió actividades grupales. '
              'Cambiá su elección a "Rutina" para poder asignarle una.', 'warning')
        return redirect(url_for('admin.editar_miembro', miembro_id=m.id))
    plantilla_id = _int_or_none(request.form.get('template_id'))
    plantilla = None
    if plantilla_id:
        plantilla = Rutina.query.filter_by(id=plantilla_id, es_template=True).first()
    if not plantilla:
        flash('Elegí una plantilla válida.', 'danger')
        return redirect(url_for('admin.editar_miembro', miembro_id=m.id))
    for r in m.rutinas:
        r.activa = False
    nueva = _clonar_rutina_para_miembro(plantilla, m)
    db.session.commit()
    flash(f'Rutina {nueva.etiqueta} asignada a {m.nombre_completo()}.', 'success')
    return redirect(url_for('admin.editar_miembro', miembro_id=m.id))


# ----------------------------- Usuarios y accesos (admin principal) -----------------------------

def _solo_principal():
    """Solo ADMIN_PRINCIPAL (.env) gestiona usuarios y permisos."""
    if not current_user.es_principal():
        abort(403)


@admin_bp.route('/usuarios')
def usuarios():
    """Gestión de accesos del backoffice: rol, permisos por sección y alta."""
    _solo_principal()
    staff = (Usuario.query.join(Rol)
             .filter(Rol.nombre.in_(['admin', 'entrenador']))
             .order_by(Usuario.email)
             .all())
    n_socios = (Usuario.query.join(Rol)
                .filter(Rol.nombre == 'usuario')
                .count())
    return render_template('admin/usuarios.html', usuarios=staff, secciones=SECCIONES,
                           n_socios=n_socios)


@admin_bp.route('/usuarios/nuevo', methods=['POST'])
def usuario_crear():
    """Alta de usuario de acceso con rol entrenador (el admin se otorga después)."""
    _solo_principal()
    nombre = (request.form.get('nombre') or '').strip()
    apellido = (request.form.get('apellido') or '').strip()
    email = (request.form.get('email') or '').strip().lower()
    if not email or '@' not in email:
        flash('Ingresá un correo válido.', 'danger')
        return redirect(url_for('admin.usuarios'))
    if Usuario.query.filter_by(email=email).first():
        flash(f'Ya existe un usuario con {email}.', 'warning')
        return redirect(url_for('admin.usuarios'))
    rol = Rol.query.filter_by(nombre='entrenador').first()
    if not rol:
        flash('No existe el rol entrenador (ejecutá el seed).', 'danger')
        return redirect(url_for('admin.usuarios'))

    username = generar_username(nombre, apellido) or email.split('@')[0]
    base = username
    n = 1
    while Usuario.query.filter_by(username=username).first():
        n += 1
        username = f'{base}{n}'
    password = _generar_password_temporal()
    u = Usuario(email=email, username=username, id_rol=rol.id,
                activo=True, debe_cambiar_password=True)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    flash(f'Usuario de acceso creado: {email} / {password} '
          '(deberá cambiar la contraseña en el primer ingreso). '
          'Desde acá le podés otorgar admin.', 'success')
    return redirect(url_for('admin.usuarios'))


@admin_bp.route('/usuarios/<int:usuario_id>/permisos', methods=['POST'])
def usuario_permisos(usuario_id):
    """Guarda los permisos por sección (solo si difieren del default del rol)."""
    _solo_principal()
    u = Usuario.query.get_or_404(usuario_id)
    if u.rol.nombre == 'usuario':
        flash('Las cuentas de socios no tienen acceso al backoffice.', 'warning')
        return redirect(url_for('admin.usuarios'))
    if u.id == current_user.id:
        flash('No podés modificar tus propios permisos.', 'warning')
        return redirect(url_for('admin.usuarios'))

    recibidas = {clave[4:] for clave in request.form if clave.startswith('sec_')}
    for seccion, _etiqueta, _icono in SECCIONES:
        if seccion == 'usuarios':
            continue  # lo decide siempre ADMIN_PRINCIPAL
        querido = seccion in recibidas
        fila = next((p for p in u.secciones if p.seccion == seccion), None)
        if querido == u.default_seccion(seccion):
            # Coincide con el default: no hace falta guardar nada
            if fila:
                db.session.delete(fila)
        elif fila:
            fila.permitido = querido
        else:
            u.secciones.append(UsuarioSeccion(seccion=seccion, permitido=querido))
    db.session.commit()
    flash(f'Permisos de {u.email} actualizados.', 'success')
    return redirect(url_for('admin.usuarios'))


@admin_bp.route('/usuarios/<int:usuario_id>/rol', methods=['POST'])
def usuario_rol(usuario_id):
    """Otorga o quita admin. Solo sobre cuentas staff: nunca sobre socios,
    y otorgar admin exige que la cuenta sea entrenador."""
    _solo_principal()
    u = Usuario.query.get_or_404(usuario_id)
    nuevo = (request.form.get('rol') or '').strip()

    if u.id == current_user.id:
        flash('No podés cambiar tu propio rol.', 'warning')
    elif u.rol.nombre == 'usuario':
        flash('No se otorga acceso de backoffice a una cuenta de socio.', 'danger')
    elif nuevo not in ('admin', 'entrenador'):
        flash('Rol inválido.', 'danger')
    elif nuevo == 'admin' and u.rol.nombre != 'entrenador':
        flash('Solo se puede otorgar admin a una cuenta con rol entrenador.', 'warning')
    else:
        rol = Rol.query.filter_by(nombre=nuevo).first()
        if not rol:
            flash('No existe el rol solicitado.', 'danger')
        else:
            u.id_rol = rol.id
            db.session.commit()
            etiqueta = 'admin' if nuevo == 'admin' else 'entrenador'
            flash(f'{u.email} ahora tiene rol {etiqueta}.', 'success')
    return redirect(url_for('admin.usuarios'))


@admin_bp.route('/usuarios/<int:usuario_id>/activo', methods=['POST'])
def usuario_activo(usuario_id):
    """Activa/desactiva una cuenta staff (corta el acceso al backoffice)."""
    _solo_principal()
    u = Usuario.query.get_or_404(usuario_id)
    if u.id == current_user.id:
        flash('No podés desactivarte a vos mismo.', 'warning')
    elif u.rol.nombre == 'usuario':
        flash('La cuenta de un socio no se gestiona desde acá.', 'warning')
    else:
        u.activo = not u.activo
        db.session.commit()
        flash(f'{u.email}: {"activa" if u.activo else "inactiva"}.', 'success')
    return redirect(url_for('admin.usuarios'))
