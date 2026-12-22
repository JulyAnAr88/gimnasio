from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import (
    ActividadGrupal,
    CondicionMedica,
    Ejercicio,
    Rutina,
    Semana,
    SocixAlergia,
    SocixCondicionMedica,
    SocixMedicamento,
)
from app.utils.calendario import DIAS_SEMANA, clases_por_dia, rango_horas

users_bp = Blueprint('users', __name__)


def _miembro_actual():
    if current_user.is_staff():
        return None
    return current_user.miembro


def _parse_decimal(valor):
    valor = (valor or '').strip()
    if not valor:
        return None
    try:
        return Decimal(valor.replace(',', '.'))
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


def _guardar_ficha_medica(miembro, form):
    """Vuelca la ficha médica y los datos personales del socio (no toca el apto físico)."""
    val = form.get('fecha_nacimiento')
    if val:
        try:
            miembro.fecha_nacimiento = date.fromisoformat(val)
        except ValueError:
            pass
    miembro.telefono = (form.get('telefono') or '').strip() or None
    miembro.direccion = (form.get('direccion') or '').strip() or None
    miembro.observaciones_medicas = (form.get('observaciones_medicas') or '').strip() or None
    miembro.contacto_emergencia_nombre = (form.get('contacto_emergencia_nombre') or '').strip() or None
    miembro.contacto_emergencia_telefono = (form.get('contacto_emergencia_telefono') or '').strip() or None

    seleccionadas = {int(v) for v in form.getlist('condiciones') if str(v).isdigit()}
    miembro.condiciones.clear()
    db.session.flush()
    for cond_id in seleccionadas:
        miembro.condiciones.append(SocixCondicionMedica(id_condicion_medica=cond_id, activa=True))

    tipos = form.getlist('alergia_tipo')
    descripciones = form.getlist('alergia_descripcion')
    reacciones = form.getlist('alergia_reaccion')
    miembro.alergias.clear()
    db.session.flush()
    for i, desc in enumerate(descripciones):
        desc = (desc or '').strip()
        if not desc:
            continue
        miembro.alergias.append(SocixAlergia(
            tipo=(tipos[i].strip() or None) if i < len(tipos) else None,
            descripcion=desc,
            reaccion=(reacciones[i].strip() or None) if i < len(reacciones) else None,
            activa=True,
        ))

    nombres = form.getlist('medicamento_nombre')
    dosis = form.getlist('medicamento_dosis')
    frecuencias = form.getlist('medicamento_frecuencia')
    motivos = form.getlist('medicamento_motivo')
    miembro.medicamentos.clear()
    db.session.flush()
    for i, nombre in enumerate(nombres):
        nombre = (nombre or '').strip()
        if not nombre:
            continue
        miembro.medicamentos.append(SocixMedicamento(
            nombre=nombre,
            dosis=(dosis[i].strip() or None) if i < len(dosis) else None,
            frecuencia=(frecuencias[i].strip() or None) if i < len(frecuencias) else None,
            motivo=(motivos[i].strip() or None) if i < len(motivos) else None,
            activa=True,
        ))

    miembro.ficha_medica_completa = True
    miembro.fecha_ficha_medica = datetime.utcnow()
    db.session.commit()


@users_bp.route('/perfil', methods=['GET', 'POST'])
@login_required
def perfil():
    """El socio edita su nombre a mostrar y su contraseña."""
    if current_user.is_staff():
        return redirect(url_for('admin.dashboard'))
    miembro = _miembro_actual()
    if not miembro:
        flash('Tu usuario no está asociado a un socio.', 'warning')
        return redirect(url_for('auth.logout'))
    if request.method == 'POST':
        nombre_mostrar = (request.form.get('nombre_mostrar') or '').strip()
        if not nombre_mostrar:
            flash('El nombre a mostrar no puede quedar vacío.', 'danger')
        else:
            miembro.nombre_mostrar = nombre_mostrar
            db.session.commit()
            flash('Perfil actualizado.', 'success')
            return redirect(url_for('users.perfil'))
    return render_template('users/perfil.html', miembro=miembro)


@users_bp.route('/ficha-medica', methods=['GET', 'POST'])
@login_required
def ficha_medica():
    if current_user.is_staff():
        return redirect(url_for('admin.dashboard'))
    miembro = _miembro_actual()
    if not miembro:
        flash('Tu usuario no está asociado a un socio.', 'warning')
        return redirect(url_for('auth.logout'))
    if request.method == 'POST':
        _guardar_ficha_medica(miembro, request.form)
        flash('Ficha médica guardada. ¡Gracias!', 'success')
        return redirect(url_for('users.dashboard'))
    condiciones = (CondicionMedica.query.filter_by(activa=True)
                   .order_by(CondicionMedica.categoria, CondicionMedica.nombre).all())
    return render_template('users/ficha_medica.html', miembro=miembro, condiciones=condiciones)


@users_bp.route('/plan', methods=['GET', 'POST'])
@login_required
def plan():
    if current_user.is_staff():
        return redirect(url_for('admin.dashboard'))
    miembro = _miembro_actual()
    if not miembro:
        flash('Tu usuario no está asociado a un socio.', 'warning')
        return redirect(url_for('auth.logout'))
    if request.method == 'POST':
        if miembro.es_mixto():
            miembro.elegir_orientacion('mixto')
            flash('Tu plan es completo: podés tener rutina y actividades grupales a la vez.', 'success')
        else:
            opcion = (request.form.get('orientacion') or '').strip()
            if opcion not in ('rutina', 'grupal'):
                flash('Elegí una opción.', 'danger')
            elif not miembro.plan:
                flash('No tenés un plan cargado. Consulta en recepción.', 'warning')
            else:
                miembro.elegir_orientacion(opcion)
                if opcion == 'rutina':
                    flash('Listo: vas a recibir rutina. Tus inscripciones en actividades '
                          'grupales se dieron de baja.', 'success')
                else:
                    flash('Listo: vas a hacer actividades grupales. No se te van a generar '
                          'rutinas nuevas.', 'success')
        db.session.commit()
        return redirect(url_for('users.plan'))
    return render_template('users/plan.html', miembro=miembro)


@users_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_staff():
        return redirect(url_for('admin.dashboard'))
    miembro = _miembro_actual()
    rutina_activa = None
    if miembro:
        rutina_activa = next((r for r in miembro.rutinas if r.activa), None)
    return render_template('users/dashboard.html', miembro=miembro, rutina_activa=rutina_activa)


@users_bp.route('/mis-rutinas')
@login_required
def mis_rutinas():
    if current_user.is_staff():
        return redirect(url_for('admin.dashboard'))
    miembro = _miembro_actual()
    rutinas = []
    if miembro:
        rutinas = sorted(miembro.rutinas, key=lambda r: r.fecha_creacion, reverse=True)
    return render_template('users/mis_rutinas.html', miembro=miembro, rutinas=rutinas)


def _avisar_rutina_completa(rutina):
    """Aviso operativo (NOTIFY_EMAIL) cuando un socio termina su rutina."""
    try:
        from app.utils.email import enviar_notificacion
        nombre = rutina.miembro.nombre_completo() if rutina.miembro else 'Un socio'
        asunto = f'Rutina {rutina.etiqueta} completada - Gimnasio'
        texto = (
            f'{nombre} terminó su rutina {rutina.etiqueta} '
            f'({rutina.dias_totales} días).\n'
            'Falta reasignarle una nueva desde el panel de administración.'
        )
        enviar_notificacion(asunto, texto)
    except Exception:  # el aviso nunca debe romper el guardado
        current_app.logger.exception('Aviso de rutina completa no enviado')


@users_bp.route('/rutina/<int:rutina_id>/completar', methods=['GET', 'POST'])
@login_required
def completar_rutina(rutina_id):
    miembro = _miembro_actual()
    rutina = Rutina.query.get_or_404(rutina_id)
    if not miembro or rutina.id_socix != miembro.id:
        abort(403)
    if request.method == 'POST':
        for re in rutina.ejercicios:
            if re.id_rutina_dia is None:
                continue  # EC y sostén son fijos por rutina
            for n, sem in enumerate(re.lista_semanas(), start=1):
                peso = _parse_decimal(request.form.get(f'semana_{n}_peso_{re.id}'))
                series = _parse_int(request.form.get(f'semana_{n}_series_{re.id}'))
                rep = (request.form.get(f'semana_{n}_rep_{re.id}') or '').strip() or None
                marcada = f'completada_{n}_{re.id}' in request.form
                if sem is None and not marcada and peso is None and series is None and rep is None:
                    continue
                if sem is None:
                    sem = Semana()
                    setattr(re, f'semana_{n}', sem)
                sem.peso, sem.series, sem.repeticiones = peso, series, rep
                sem.completada = marcada
        estado_anterior = rutina.estado
        rutina.recalcular_estado()
        db.session.commit()
        if rutina.estado == 'completa' and estado_anterior != 'completa':
            _avisar_rutina_completa(rutina)
        if rutina.estado == 'completa':
            flash('¡Rutina completada! Se notificó a tu entrenador para que te asigne una nueva.', 'success')
        else:
            flash('Avance guardado.', 'success')
        return redirect(url_for('users.mis_rutinas'))
    return render_template('users/completar_rutina.html', miembro=miembro, rutina=rutina)


@users_bp.route('/actividades')
@login_required
def actividades():
    if current_user.is_staff():
        return redirect(url_for('activities.index'))
    miembro = _miembro_actual()
    actividades = ActividadGrupal.query.filter_by(activa=True).order_by(ActividadGrupal.nombre).all()
    inscriptas = set()
    if miembro:
        inscriptas = {i.id_actividad_grupal for i in miembro.actividades_inscriptas if i.activa}
    grupos = clases_por_dia(actividades)
    return render_template('users/actividades.html', miembro=miembro,
                           actividades=actividades, inscriptas=inscriptas,
                           dias_semana=DIAS_SEMANA, grupos=grupos, horas=rango_horas(grupos))


@users_bp.route('/tabata')
@login_required
def tabata():
    if current_user.is_staff():
        return redirect(url_for('admin.dashboard'))
    miembro = _miembro_actual()
    rutina = None
    if miembro:
        rutina = next((r for r in miembro.rutinas if r.activa), None)
    ejercicios = Ejercicio.query.filter_by(activo=True).order_by(Ejercicio.nombre).all()
    return render_template('users/tabata.html', miembro=miembro, rutina=rutina, ejercicios=ejercicios)
