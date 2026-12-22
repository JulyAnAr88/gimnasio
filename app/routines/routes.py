from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Ejercicio, Miembro, Rutina, RutinaDia, RutinaEjercicio, Semana
from app.utils.pdf import generar_pdf_admin_completo, generar_pdf_planilla_vacia, generar_pdf_usuario

routines_bp = Blueprint('routines', __name__)


def _admin_required():
    if not current_user.is_authenticated or not current_user.is_staff():
        abort(403)


def _parse_decimal(valor):
    valor = (valor or '').strip().replace(',', '.')
    if not valor:
        return None
    try:
        return Decimal(valor)
    except (InvalidOperation, ValueError):
        return None


def _parse_int(valor):
    valor = (valor or '').strip()
    if not valor:
        return None
    try:
        return int(valor)
    except ValueError:
        return None


def _crear_semana(peso, series, rep):
    peso = _parse_decimal(peso)
    series = _parse_int(series)
    rep = (rep or '').strip() or None
    if peso is None and series is None and rep is None:
        return None
    return Semana(peso=peso, series=series, repeticiones=rep)


def _serializar_ejercicio(re):
    sem1 = re.semana_1
    return {
        'id': re.id,
        'id_ejercicio': re.id_ejercicio,
        'series': (sem1.series if sem1 and sem1.series is not None else '') or '',
        'repeticiones': (sem1.repeticiones if sem1 else '') or '',
        'peso': str(sem1.peso) if sem1 and sem1.peso is not None else '',
        'descanso': re.descanso or '',
    }


def _serializar_rutina(rutina):
    if not rutina:
        return None
    dias = []
    for dia in rutina.dias:
        dias.append({
            'numero_dia': dia.numero_dia,
            'nombre_dia': dia.nombre_dia or '',
            'ejercicios': [_serializar_ejercicio(re) for re in dia.ejercicios],
        })
    return {
        'nombre': rutina.nombre or '',
        'mes': rutina.mes,
        'numero': rutina.numero,
        'etiqueta': rutina.etiqueta,
        'dias': dias,
        'precalentamiento': [_serializar_ejercicio(re) for re in rutina.precalentamientos],
        'sosten': [_serializar_ejercicio(re) for re in rutina.sostenes],
    }


def _dias_desde_form(form, total):
    return [{'numero_dia': n, 'nombre_dia': form.get(f'nombre_dia_{n}') or None}
            for n in range(1, total + 1)]


def _guardar_extra(rutina, form, prefix, flag):
    """Guarda las 3 filas de EC o de Sostén (sin día, a nivel rutina)."""
    flag_kw = {'es_precalentamiento': True} if flag == 'ec' else {'es_sosten': True}
    for n in range(1, 4):
        ex_id = _parse_int(form.get(f'{prefix}_ejercicio_{n}'))
        if not ex_id:
            continue
        re = RutinaEjercicio(
            id_rutina=rutina.id,
            id_rutina_dia=None,
            id_ejercicio=ex_id,
            orden=n,
            descanso=(form.get(f'{prefix}_descanso_{n}') or '').strip() or None,
            **flag_kw,
        )
        sem = _crear_semana(form.get(f'{prefix}_peso_{n}'), form.get(f'{prefix}_series_{n}'),
                            form.get(f'{prefix}_rep_{n}'))
        if sem:
            re.semana_1 = sem
        db.session.add(re)


def _guardar_rutina(rutina, form):
    total = int(form.get('dias_totales', 1) or 1)
    total = max(1, min(7, total))
    rutina.nombre = (form.get('nombre') or '').strip() or None
    rutina.dias_totales = total
    rutina.tipo = form.get('tipo', rutina.tipo or 'rutina_principal')
    rutina.objetivo = form.get('objetivo')
    rutina.observaciones = form.get('observaciones')
    if form.get('es_template') is not None:
        rutina.es_template = bool(form.get('es_template'))
    if 'permitir_exportar_pdf' in form or rutina.es_template:
        rutina.permitir_exportar_pdf = form.get('permitir_exportar_pdf') == 'on'

    for re in RutinaEjercicio.query.filter_by(id_rutina=rutina.id).all():
        db.session.delete(re)
    for dia in RutinaDia.query.filter_by(id_rutina=rutina.id).all():
        db.session.delete(dia)
    db.session.flush()

    for d in _dias_desde_form(form, total):
        db.session.add(RutinaDia(id_rutina=rutina.id, numero_dia=d['numero_dia'],
                                 nombre_dia=d['nombre_dia'], orden=d['numero_dia']))
    db.session.flush()

    dias_map = {d.numero_dia: d.id for d in RutinaDia.query.filter_by(id_rutina=rutina.id).all()}

    # Precalentamiento (EC) y Sostén: a nivel rutina
    _guardar_extra(rutina, form, 'ec', 'ec')
    _guardar_extra(rutina, form, 'sosten', 'sosten')

    # Ejercicios por día
    exercise_ids = form.getlist('exercise_id')
    dia_numeros = form.getlist('dia_numero')
    series = form.getlist('series')
    repeticiones = form.getlist('repeticiones')
    pesos = form.getlist('peso')
    descansos = form.getlist('descanso')
    for idx, ex_id in enumerate(exercise_ids):
        if not ex_id:
            continue
        numero = int(dia_numeros[idx]) if idx < len(dia_numeros) and dia_numeros[idx] else 1
        day_id = dias_map.get(numero) or list(dias_map.values())[0]
        re = RutinaEjercicio(
            id_rutina=rutina.id,
            id_rutina_dia=day_id,
            id_ejercicio=int(ex_id),
            orden=idx + 1,
            descanso=descansos[idx] if idx < len(descansos) else None,
        )
        sem = _crear_semana(
            pesos[idx] if idx < len(pesos) else None,
            series[idx] if idx < len(series) else None,
            repeticiones[idx] if idx < len(repeticiones) else None,
        )
        if sem:
            re.semana_1 = sem
        db.session.add(re)
    db.session.commit()


@routines_bp.route('/')
@login_required
def index():
    _admin_required()
    rutinas = Rutina.query.order_by(Rutina.fecha_creacion.desc()).all()
    return render_template('routines/index.html', rutinas=rutinas)


@routines_bp.route('/templates')
@login_required
def templates():
    _admin_required()
    rutinas = Rutina.query.filter_by(es_template=True).order_by(Rutina.nombre).all()
    return render_template('routines/templates.html', rutinas=rutinas)


@routines_bp.route('/nueva', methods=['GET', 'POST'])
@login_required
def nueva():
    _admin_required()
    ejercicios = Ejercicio.query.filter_by(activo=True).order_by(Ejercicio.nombre).all()
    if request.method == 'POST':
        r = Rutina(nombre=request.form.get('nombre', 'Nueva rutina').strip() or 'Nueva rutina',
                   dias_totales=1, tipo='rutina_principal', id_usuario_creador=current_user.id)
        db.session.add(r)
        db.session.flush()
        _guardar_rutina(r, request.form)
        r.es_template = True
        db.session.commit()
        flash('Plantilla creada', 'success')
        return redirect(url_for('routines.templates'))
    return render_template('routines/builder.html', rutina=None, rutina_data=None,
                           ejercicios=ejercicios, miembro=None, es_socix=False)


@routines_bp.route('/socix/<int:socix_id>/nueva', methods=['GET', 'POST'])
@login_required
def nueva_para_socix(socix_id):
    _admin_required()
    miembro = Miembro.query.get_or_404(socix_id)
    if miembro.bloqueado_para_rutina:
        flash('Plan excluyente: este socio eligió actividades grupales. '
              'Cambiá su elección a "Rutina" para poder crearle una.', 'warning')
        return redirect(url_for('admin.miembros'))
    ejercicios = Ejercicio.query.filter_by(activo=True).order_by(Ejercicio.nombre).all()
    dias_plan = miembro.plan.dias_rutina if miembro.plan else 3
    if request.method == 'POST':
        for previa in miembro.rutinas:
            if previa.activa:
                previa.activa = False
        mes, numero = miembro.proxima_clave_rutina()
        r = Rutina(
            id_socix=miembro.id,
            mes=mes,
            numero=numero,
            dias_totales=dias_plan,
            tipo='rutina_principal',
            id_usuario_creador=current_user.id,
            es_template=False,
            estado='asignada',
            activa=True,
        )
        db.session.add(r)
        db.session.flush()
        _guardar_rutina(r, request.form)
        flash(f'Rutina {r.etiqueta} creada para {miembro.nombre_completo()}.', 'success')
        return redirect(url_for('admin.miembros'))
    return render_template('routines/builder.html', rutina=None, rutina_data=None,
                           ejercicios=ejercicios, miembro=miembro, es_socix=True,
                           dias_default=dias_plan, clave=miembro.proxima_clave_rutina())


@routines_bp.route('/<int:rutina_id>/editar', methods=['GET', 'POST'])
@login_required
def editar(rutina_id):
    _admin_required()
    rutina = Rutina.query.get_or_404(rutina_id)
    ejercicios = Ejercicio.query.filter_by(activo=True).order_by(Ejercicio.nombre).all()
    if request.method == 'POST':
        _guardar_rutina(rutina, request.form)
        flash('Rutina actualizada', 'success')
        if rutina.es_template:
            return redirect(url_for('routines.templates'))
        return redirect(url_for('admin.miembros') if rutina.id_socix else url_for('routines.index'))
    return render_template('routines/builder.html', rutina=rutina, rutina_data=_serializar_rutina(rutina),
                           ejercicios=ejercicios, miembro=rutina.miembro, es_socix=bool(rutina.id_socix),
                           dias_default=rutina.dias_totales, clave=(rutina.mes, rutina.numero))


@routines_bp.route('/socix/<int:socix_id>')
@login_required
def historial_socix(socix_id):
    """Todas las rutinas del socio (activas y terminadas), para la administración."""
    _admin_required()
    miembro = Miembro.query.get_or_404(socix_id)
    rutinas = sorted(miembro.rutinas, key=lambda r: r.fecha_creacion, reverse=True)
    return render_template('routines/historial.html', miembro=miembro, rutinas=rutinas)


@routines_bp.route('/<int:rutina_id>')
@login_required
def detalle(rutina_id):
    rutina = Rutina.query.get_or_404(rutina_id)
    if not current_user.is_staff():
        if not current_user.miembro or rutina.id_socix != current_user.miembro.id:
            abort(403)
    return render_template('routines/detalle.html', rutina=rutina)


@routines_bp.route('/<int:rutina_id>/export/usuario')
@login_required
def export_pdf_usuario(rutina_id):
    rutina = Rutina.query.get_or_404(rutina_id)
    if not current_user.is_staff():
        if not current_user.miembro or rutina.id_socix != current_user.miembro.id:
            abort(403)
    pdf = generar_pdf_usuario(rutina, rutina.miembro)
    return send_file(pdf, mimetype='application/pdf', as_attachment=True,
                     download_name=f'rutina_{rutina.id}.pdf')


@routines_bp.route('/<int:rutina_id>/export/admin')
@login_required
def export_pdf_admin(rutina_id):
    _admin_required()
    rutina = Rutina.query.get_or_404(rutina_id)
    pdf = generar_pdf_admin_completo(rutina, rutina.miembro)
    return send_file(pdf, mimetype='application/pdf', as_attachment=True,
                     download_name=f'rutina_completa_{rutina.id}.pdf')


@routines_bp.route('/<int:rutina_id>/export/vacia')
@login_required
def export_pdf_vacia(rutina_id):
    _admin_required()
    rutina = Rutina.query.get_or_404(rutina_id)
    dias = [d.numero_dia for d in rutina.dias]
    pdf = generar_pdf_planilla_vacia(rutina=rutina, miembro=rutina.miembro, dias=dias)
    return send_file(pdf, mimetype='application/pdf', as_attachment=True,
                     download_name=f'planilla_vacia_{rutina.id}.pdf')


@routines_bp.route('/<int:rutina_id>/eliminar', methods=['POST'])
@login_required
def eliminar(rutina_id):
    _admin_required()
    rutina = Rutina.query.get_or_404(rutina_id)
    db.session.delete(rutina)
    db.session.commit()
    flash('Rutina eliminada', 'info')
    return redirect(url_for('routines.index'))
