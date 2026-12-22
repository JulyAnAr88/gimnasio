"""Rutas de pagos del socio, gestión de familia y webhook de MercadoPago.

La gestión admin de pagos (efectivo, filtros, finanzas) vive en app/admin/routes.py.
"""
import json

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import csrf, db
from app.models import Miembro, Pago, PagoDetalle, Plan
from app.pagos import mercadopago, services

pagos_bp = Blueprint('pagos', __name__, url_prefix='/pagos')


def _miembro_actual():
    if not current_user.is_authenticated or not current_user.is_user():
        abort(403)
    m = current_user.miembro
    if not m:
        abort(403)
    return m


@pagos_bp.route('/')
@login_required
def index():
    m = _miembro_actual()
    familia = m.familia if m.es_de_familia() else None
    es_responsable = bool(m.es_responsable_pago and familia)

    if es_responsable:
        total, _ = services.cuota_familia(familia)
        puede_pagar = True
        concepto_cuota = 'Cuota familiar'
    elif familia:
        # Miembro de familia: la cuota la gestiona el responsable.
        total, _ = services.cuota_familia(familia)
        puede_pagar = False
        concepto_cuota = 'Cuota familiar'
    else:
        total, _ = services.cuota_solo(m)
        puede_pagar = True
        concepto_cuota = 'Cuota'

    periodos = services.proximos_periodos(m)
    # Historial: pagos que pagué yo + pagos que me cubren (familia)
    historial = (Pago.query
                 .join(PagoDetalle, PagoDetalle.id_pago == Pago.id)
                 .filter(db.or_(Pago.id_socix == m.id, PagoDetalle.id_socix == m.id),
                         Pago.estado == 'aprobado')
                 .distinct()
                 .order_by(Pago.fecha_pago.desc())
                 .limit(12)
                 .all())

    # Datos para el editor de familia y la previsualización del monto
    planes = (Plan.query
              .filter(Plan.activo.is_(True), Plan.tipo_plan != 'familiar')
              .order_by(Plan.nombre).all())
    plan_familiar = Plan.query.filter_by(tipo_plan='familiar', activo=True).first()
    miembros_editor = []
    if familia:
        miembros_editor = [
            {'miembro': x, 'plan': x.plan}
            for x in familia.miembros
            if x.id != m.id and x.plan and not x.plan.es_familiar()
        ]

    en_mora = services.mora_aplica()
    planes_json = json.dumps({
        'planes': [{'id': pl.id, 'nombre': pl.nombre, 'precio': float(pl.precio)} for pl in planes],
        'descuento': int(services.descuento_familiar_de(familia) or 0),
        'recargo': int(services.recargo_mora()),
        'enMora': en_mora,
        'minMiembros': services.MINIMO_MIEMBROS_FAMILIA,
    })
    return render_template(
        'pagos/socio.html',
        planes_json=planes_json,
        miembro=m,
        familia=familia,
        es_responsable=es_responsable,
        puede_pagar=puede_pagar,
        concepto_cuota=concepto_cuota,
        cuota=total,
        periodos=periodos,
        historial=historial,
        planes=planes,
        plan_familiar=plan_familiar,
        miembros_editor=miembros_editor,
        en_mora=en_mora,
        descuento_familiar=int(services.descuento_familiar_de(familia) or 0),
        recargo_mora=int(services.recargo_mora()),
        dia_limite=current_app.config.get('MORA_DIA_LIMITE', 10),
    )


@pagos_bp.route('/familia/buscar')
@login_required
def familia_buscar():
    """Busca socios disponibles para agregar a la familia."""
    _miembro_actual()
    q = (request.args.get('q') or '').strip()
    if len(q) < 2:
        return jsonify(resultados=[])
    like = f'%{q}%'
    candidatos = (Miembro.query
                  .filter(Miembro.estado == 'activo',
                          db.or_(Miembro.nombre.ilike(like),
                                 Miembro.apellido.ilike(like),
                                 Miembro.dni.ilike(like),
                                 Miembro.nombre_mostrar.ilike(like)))
                  .order_by(Miembro.apellido, Miembro.nombre)
                  .limit(10)
                  .all())
    yoid = current_user.miembro.id if current_user.miembro else 0
    familia_actual = current_user.miembro.familia.id if current_user.miembro and current_user.miembro.familia else None
    resultados = []
    for c in candidatos:
        if c.id == yoid:
            continue
        en_otra = bool(c.id_familia and c.id_familia != familia_actual)
        resultados.append({
            'id': c.id,
            'nombre': c.nombre_mostrar or c.nombre_completo(),
            'dni': c.dni or '',
            'plan': c.plan.nombre if c.plan else 'sin plan',
            'disponible': not en_otra and not c.es_responsable_pago,
        })
    return jsonify(resultados=resultados)


@pagos_bp.route('/familia/guardar', methods=['POST'])
@login_required
def familia_guardar():
    m = _miembro_actual()
    if m.id_familia and not m.es_responsable_pago:
        flash('Pertenecés a una familia: solo el responsable puede modificarla.', 'warning')
        return redirect(url_for('pagos.index'))

    ids = request.form.getlist('miembro_id')
    planes = request.form.getlist('plan_id')
    nombre = (request.form.get('nombre_familia') or '').strip()

    if len(ids) != len(planes):
        flash('Cada miembro debe tener un plan seleccionado.', 'danger')
        return redirect(url_for('pagos.index'))

    miembros_data = []
    for mid, pid in zip(ids, planes, strict=True):
        miembro = Miembro.query.get(int(mid)) if mid else None
        plan = Plan.query.get(int(pid)) if pid else None
        if not miembro or not plan:
            flash('Selección de miembro o plan inválida.', 'danger')
            return redirect(url_for('pagos.index'))
        miembros_data.append({'miembro': miembro, 'plan': plan})

    # Plan propio del responsable (opcional): vacío/familiar = "solo pago"
    responsable_plan = None
    rp_id = (request.form.get('responsable_plan_id') or '').strip()
    if rp_id:
        responsable_plan = Plan.query.get(int(rp_id)) if rp_id.isdigit() else None
        if responsable_plan is None or responsable_plan.es_familiar():
            flash('Plan del responsable inválido.', 'danger')
            return redirect(url_for('pagos.index'))

    familia, errores = services.guardar_familia(
        m, miembros_data, nombre=nombre or None, responsable_plan=responsable_plan)
    if errores:
        for e in errores:
            flash(e, 'danger')
        return redirect(url_for('pagos.index'))

    total, _ = services.cuota_familia(familia)
    flash(f'Familia guardada ({len(miembros_data)} miembros). '
          f'Cuota mensual: ${total:.0f}.', 'success')
    return redirect(url_for('pagos.index'))


@pagos_bp.route('/familia/eliminar', methods=['POST'])
@login_required
def familia_eliminar():
    m = _miembro_actual()
    if not m.es_responsable_pago or not m.familia:
        flash('No sos responsable de ninguna familia.', 'warning')
        return redirect(url_for('pagos.index'))
    services.eliminar_familia(m.familia)
    flash('Familia eliminada. Los miembros conservan sus planes individuales.', 'info')
    return redirect(url_for('pagos.index'))


@pagos_bp.route('/iniciar', methods=['POST'])
@login_required
def iniciar():
    m = _miembro_actual()
    periodo = request.form.get('periodo')
    if not periodo or periodo not in services.proximos_periodos(m, cantidad=12):
        flash('Período inválido.', 'danger')
        return redirect(url_for('pagos.index'))

    if m.es_de_familia() and not m.es_responsable_pago:
        flash('Tu cuota la gestiona el responsable de tu familia.', 'info')
        return redirect(url_for('pagos.index'))

    if m.es_de_familia() and m.familia:
        total, lineas = services.cuota_familia(m.familia)
        concepto = f'Cuota familiar {periodo}'
    else:
        total, lineas = services.cuota_solo(m)
        concepto = f'Cuota {periodo}'

    if total <= 0:
        flash('No hay cuota pendiente para ese período.', 'info')
        return redirect(url_for('pagos.index'))

    pago = services.crear_pago_desde_lineas(
        m, lineas, metodo='mercadopago', concepto=concepto, periodo=periodo,
    )

    base = current_app.config['APP_BASE_URL'].rstrip('/')
    items = [{
        'title': concepto,
        'quantity': 1,
        'unit_price': float(total),
        'currency_id': current_app.config.get('MP_CURRENCY', 'ARS'),
    }]
    try:
        preferencia = mercadopago.crear_preferencia(
            items=items,
            payer={'email': m.email} if m.email else None,
            back_urls={
                'success': f'{base}/pagos/resultado',
                'failure': f'{base}/pagos/resultado',
                'pending': f'{base}/pagos/resultado',
            },
            notification_url=f'{base}/pagos/webhook/mercadopago',
            external_reference=f'pago-{pago.id}',
            statement_descriptor='GIMNASIO',
            metadata={'id_pago': pago.id, 'id_socix': m.id, 'periodo': periodo},
        )
    except Exception:
        current_app.logger.exception('No se pudo crear la preferencia de MercadoPago')
        flash('El pago online no está disponible en este momento '
              '(MercadoPago sin configurar). Consultá en recepción.', 'danger')
        return redirect(url_for('pagos.index'))
    pago.id_preferencia_mp = preferencia.get('id')
    db.session.commit()

    url = mercadopago.init_point(preferencia)
    if not url:
        flash('No se pudo iniciar el pago.', 'danger')
        return redirect(url_for('pagos.index'))
    return redirect(url)


@pagos_bp.route('/resultado')
@login_required
def resultado():
    """Back URL de MercadoPago: confirma el estado contra la API."""
    m = _miembro_actual()
    ext_ref = request.args.get('external_reference') or ''
    collection_status = request.args.get('collection_status') or ''
    if not ext_ref.startswith('pago-'):
        flash('Referencia de pago inválida.', 'warning')
        return redirect(url_for('pagos.index'))
    try:
        pago_id = int(ext_ref.split('-', 1)[1])
    except ValueError:
        abort(400)
    pago = Pago.query.get_or_404(pago_id)
    if pago.id_socix != m.id:
        abort(403)

    # Confirmar contra la API (nunca confiar solo en query params)
    estado_mp = collection_status or 'pending'
    if pago.id_preferencia_mp:
        try:
            payment_id = request.args.get('collection_id') or request.args.get('payment_id')
            if payment_id:
                pago_mp = mercadopago.obtener_pago(payment_id)
                estado_mp = pago_mp.get('status', estado_mp)
                pago.id_pago_mp = str(pago_mp.get('id') or payment_id)
                pago.estado_mp = estado_mp
        except Exception:
            current_app.logger.exception('Error confirmando pago MP %s', pago.id)

    if estado_mp == 'approved':
        services.aplicar_pago_aprobado(pago)
        flash('¡Pago acreditado! Tu membresía fue extendida.', 'success')
    elif estado_mp in ('pending', 'in_process'):
        pago.estado = 'pendiente'
        pago.estado_mp = estado_mp
        db.session.commit()
        flash('Tu pago está en proceso. Te avisaremos cuando se acredite.', 'info')
    else:
        pago.estado = 'rechazado'
        pago.estado_mp = estado_mp
        db.session.commit()
        flash('El pago no pudo procesarse. Intenta nuevamente.', 'danger')
    return redirect(url_for('pagos.index'))


@pagos_bp.route('/webhook/mercadopago', methods=['POST', 'GET'])
@csrf.exempt
def webhook_mp():
    """Webhook de MercadoPago (IPN/PCN). Siempre confirma contra la API."""
    data = request.get_json(silent=True) or {}
    tipo = data.get('type') or request.args.get('type')
    payment_id = (data.get('data') or {}).get('id') or request.args.get('data.id') or request.args.get('id')
    if tipo != 'payment' or not payment_id:
        return jsonify(ok=True), 200
    try:
        pago_mp = mercadopago.obtener_pago(payment_id)
    except Exception:
        current_app.logger.exception('Error obteniendo pago MP %s', payment_id)
        return jsonify(ok=False), 500

    ext_ref = pago_mp.get('external_reference') or ''
    if not ext_ref.startswith('pago-'):
        return jsonify(ok=True), 200
    try:
        pago_id = int(ext_ref.split('-', 1)[1])
    except ValueError:
        return jsonify(ok=True), 200

    pago = Pago.query.get(pago_id)
    if not pago:
        return jsonify(ok=True), 200

    estado_mp = pago_mp.get('status', '')
    pago.id_pago_mp = str(pago_mp.get('id') or payment_id)
    pago.estado_mp = estado_mp
    # Validar monto contra lo esperado
    monto_mp = pago_mp.get('transaction_amount')
    if monto_mp is not None and abs(float(monto_mp) - float(pago.monto)) > 0.01:
        pago.estado = 'revision'
        db.session.commit()
        current_app.logger.warning('Pago %s: monto MP %.2f != esperado %.2f',
                                   pago.id, float(monto_mp), float(pago.monto))
        return jsonify(ok=True), 200

    if estado_mp == 'approved':
        services.aplicar_pago_aprobado(pago)
    elif estado_mp in ('rejected', 'cancelled'):
        pago.estado = 'rechazado' if estado_mp == 'rejected' else 'cancelado'
        db.session.commit()
    return jsonify(ok=True), 200
