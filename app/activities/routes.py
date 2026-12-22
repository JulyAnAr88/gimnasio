import json
from datetime import time as time_cls

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import ActividadGrupal, Entrenador, Horario, Miembro, MiembroActividadGrupal
from app.utils.calendario import DIAS_SEMANA, clases_por_dia, rango_horas

activities_bp = Blueprint('activities', __name__)

VISTAS = ('lista', 'calendario')


def _parse_hora(valor):
    if not valor:
        return None
    try:
        horas, minutos = str(valor).split(':')[:2]
        return time_cls(int(horas), int(minutos))
    except (ValueError, TypeError):
        return None


def _parse_horarios(form):
    """Convierte el JSON del editor (días + clases) en objetos Horario."""
    try:
        data = json.loads(form.get('horarios_json') or '[]')
    except (ValueError, TypeError):
        data = []
    resultado = []
    if not isinstance(data, list):
        return resultado
    orden = 0
    for bloque in data:
        if not isinstance(bloque, dict):
            continue
        dia = (bloque.get('dia') or '').strip()
        dia = next((d for d in DIAS_SEMANA if d.lower() == dia.lower()), None)
        if not dia:
            continue
        for clase in bloque.get('clases', []) or []:
            if not isinstance(clase, dict):
                continue
            inicio = _parse_hora(clase.get('inicio'))
            fin = _parse_hora(clase.get('fin'))
            if not inicio or not fin or fin <= inicio:
                continue
            resultado.append(Horario(dia_semana=dia, hora_inicio=inicio,
                                     hora_fin=fin, orden=orden))
            orden += 1
    return resultado


def _horarios_a_json(actividad):
    bloques, indice = [], {}
    for h in sorted(actividad.horarios, key=lambda x: x.orden):
        if h.dia_semana not in indice:
            indice[h.dia_semana] = {'dia': h.dia_semana, 'clases': []}
            bloques.append(indice[h.dia_semana])
        indice[h.dia_semana]['clases'].append({
            'inicio': h.hora_inicio.strftime('%H:%M'),
            'fin': h.hora_fin.strftime('%H:%M'),
        })
    return bloques


def _admin_required():
    if not current_user.is_authenticated or not current_user.is_staff():
        abort(403)


def _int_or_none(valor):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def _entrenadores():
    return Entrenador.query.filter_by(activo=True).order_by(Entrenador.apellido, Entrenador.nombre).all()


def _inscriptos_activos(actividad):
    return sorted([i for i in actividad.inscripciones if i.activa],
                  key=lambda i: (i.miembro.apellido, i.miembro.nombre))


@activities_bp.route('/<int:actividad_id>/socios', methods=['GET', 'POST'])
@login_required
def socios(actividad_id):
    """Alta y baja de socios en una actividad grupal."""
    _admin_required()
    a = ActividadGrupal.query.get_or_404(actividad_id)
    if request.method == 'POST':
        if request.form.get('quitar'):
            inscripcion_id = _int_or_none(request.form.get('inscripcion_id'))
            inscripcion = MiembroActividadGrupal.query.filter_by(
                id=inscripcion_id, id_actividad_grupal=a.id, activa=True).first()
            if inscripcion:
                inscripcion.activa = False
                m = inscripcion.miembro
                m.tiene_actividades_grupales = any(
                    i.activa for i in m.actividades_inscriptas if i.id != inscripcion.id)
                m.aplicar_regla_exclusion()
                db.session.commit()
                flash(f'{m.nombre_completo()} dejó la actividad.', 'info')
            return redirect(url_for('activities.socios', actividad_id=a.id))

        socio_id = _int_or_none(request.form.get('socio_id'))
        m = Miembro.query.get(socio_id) if socio_id else None
        if not m:
            flash('Elegí un socio.', 'danger')
        elif not m.puede_inscribirse_actividades():
            flash('Plan excluyente: este socio debe elegir "Actividades grupales" en su plan '
                  '(o tener plan completo) para poder inscribirlo.', 'warning')
        else:
            existe = MiembroActividadGrupal.query.filter_by(
                id_socix=m.id, id_actividad_grupal=a.id, activa=True).first()
            if existe:
                flash(f'{m.nombre_completo()} ya está inscripto.', 'info')
            else:
                db.session.add(MiembroActividadGrupal(
                    id_socix=m.id, id_actividad_grupal=a.id, activa=True))
                m.tiene_actividades_grupales = True
                m.aplicar_regla_exclusion()
                db.session.commit()
                flash(f'{m.nombre_completo()} agregado a {a.nombre}.', 'success')
        return redirect(url_for('activities.socios', actividad_id=a.id))

    inscriptos = _inscriptos_activos(a)
    ids_inscriptos = {i.id_socix for i in inscriptos}
    disponibles = (Miembro.query.filter(Miembro.estado == 'activo')
                   .order_by(Miembro.apellido, Miembro.nombre).all())
    disponibles = [m for m in disponibles
                   if m.id not in ids_inscriptos and m.puede_inscribirse_actividades()]
    return render_template('activities/socios.html', act=a, inscriptos=inscriptos,
                           disponibles=disponibles)


@activities_bp.route('/')
@login_required
def index():
    _admin_required()
    vista = request.args.get('vista', 'lista')
    if vista not in VISTAS:
        vista = 'lista'
    actividades = ActividadGrupal.query.order_by(ActividadGrupal.nombre).all()
    grupos = clases_por_dia(actividades)
    return render_template('activities/index.html', actividades=actividades, vista=vista,
                           dias_semana=DIAS_SEMANA, grupos=grupos, horas=rango_horas(grupos))


@activities_bp.route('/horarios/<int:horario_id>/mover', methods=['POST'])
@login_required
def mover_horario(horario_id):
    """Mueve un horario a otro día de la semana (drag & drop del calendario)."""
    _admin_required()
    h = Horario.query.get_or_404(horario_id)
    datos = request.get_json(silent=True) or request.form
    dia = (datos.get('dia_semana') or '').strip()
    if dia not in DIAS_SEMANA:
        return jsonify(ok=False, error='Día inválido'), 400
    h.dia_semana = dia
    db.session.commit()
    return jsonify(ok=True, dia=h.dia_semana, actividad=h.actividad.nombre,
                   inicio=h.hora_inicio.strftime('%H:%M'),
                   fin=h.hora_fin.strftime('%H:%M'))


@activities_bp.route('/horarios/<int:horario_id>/duracion', methods=['POST'])
@login_required
def duracion_horario(horario_id):
    """Cambia la hora de fin de un horario (agrandar/achicar el chip del calendario).

    La duración mínima de una clase es de 1 hora y se mueve en pasos de 30 minutos.
    """
    _admin_required()
    h = Horario.query.get_or_404(horario_id)
    datos = request.get_json(silent=True) or request.form
    fin = _parse_hora(datos.get('hora_fin'))
    if not fin:
        return jsonify(ok=False, error='Hora inválida (usá el formato HH:MM).'), 400
    duracion = (fin.hour * 60 + fin.minute) - (h.hora_inicio.hour * 60 + h.hora_inicio.minute)
    if duracion < 60:
        return jsonify(ok=False, error='La clase dura al menos 1 hora.'), 400
    h.hora_fin = fin
    db.session.commit()
    return jsonify(ok=True, actividad=h.actividad.nombre, dia=h.dia_semana,
                   inicio=h.hora_inicio.strftime('%H:%M'),
                   fin=h.hora_fin.strftime('%H:%M'))


@activities_bp.route('/nueva', methods=['GET', 'POST'])
@login_required
def nueva():
    _admin_required()
    if request.method == 'POST':
        a = ActividadGrupal(
            nombre=request.form.get('nombre', '').strip(),
            disciplina=request.form.get('disciplina'),
            descripcion=request.form.get('descripcion'),
            imagen_url=request.form.get('imagen_url'),
            cupos=request.form.get('cupos') or None,
            id_entrenador=_int_or_none(request.form.get('entrenador_id')),
            observaciones=request.form.get('observaciones'),
        )
        a.horarios = _parse_horarios(request.form)
        db.session.add(a)
        db.session.commit()
        flash('Actividad creada', 'success')
        return redirect(url_for('activities.index'))
    return render_template('activities/form.html', act=None, dias_semana=DIAS_SEMANA,
                           horarios_iniciales=[], entrenadores=_entrenadores())


@activities_bp.route('/<int:actividad_id>/editar', methods=['GET', 'POST'])
@login_required
def editar(actividad_id):
    _admin_required()
    a = ActividadGrupal.query.get_or_404(actividad_id)
    if request.method == 'POST':
        a.nombre = request.form.get('nombre', a.nombre).strip()
        a.disciplina = request.form.get('disciplina')
        a.descripcion = request.form.get('descripcion')
        a.imagen_url = request.form.get('imagen_url')
        a.cupos = request.form.get('cupos') or None
        a.id_entrenador = _int_or_none(request.form.get('entrenador_id'))
        a.horarios = _parse_horarios(request.form)
        a.observaciones = request.form.get('observaciones')
        db.session.commit()
        flash('Actividad actualizada', 'success')
        return redirect(url_for('activities.index'))
    return render_template('activities/form.html', act=a, dias_semana=DIAS_SEMANA,
                           horarios_iniciales=_horarios_a_json(a),
                           entrenadores=_entrenadores())


@activities_bp.route('/<int:actividad_id>/eliminar', methods=['POST'])
@login_required
def eliminar(actividad_id):
    _admin_required()
    a = ActividadGrupal.query.get_or_404(actividad_id)
    db.session.delete(a)
    db.session.commit()
    flash('Actividad eliminada', 'info')
    return redirect(url_for('activities.index'))
