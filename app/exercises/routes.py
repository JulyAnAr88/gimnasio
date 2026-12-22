from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Ejercicio

exercises_bp = Blueprint('exercises', __name__)


def _admin_required():
    if not current_user.is_authenticated or not current_user.is_staff():
        abort(403)


@exercises_bp.route('/')
@login_required
def index():
    _admin_required()
    q = request.args.get('q', '').strip()
    query = Ejercicio.query
    if q:
        query = query.filter(Ejercicio.nombre.ilike(f'%{q}%'))
    ejercicios = query.order_by(Ejercicio.nombre).all()
    return render_template('exercises/index.html', ejercicios=ejercicios, q=q)


@exercises_bp.route('/nuevo', methods=['GET', 'POST'])
@login_required
def nuevo():
    _admin_required()
    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        if not nombre:
            flash('El nombre es obligatorio', 'danger')
            return render_template('exercises/form.html', ej=None)
        ej = Ejercicio(
            nombre=nombre,
            grupo_muscular=request.form.get('grupo_muscular'),
            categoria=request.form.get('categoria'),
            descripcion=request.form.get('descripcion'),
            instrucciones=request.form.get('instrucciones'),
            imagen_url=request.form.get('imagen_url'),
            video_url=request.form.get('video_url'),
            es_precalentamiento=bool(request.form.get('es_precalentamiento')),
        )
        db.session.add(ej)
        db.session.commit()
        flash('Ejercicio creado', 'success')
        return redirect(url_for('exercises.index'))
    return render_template('exercises/form.html', ej=None)


@exercises_bp.route('/<int:ejercicio_id>/editar', methods=['GET', 'POST'])
@login_required
def editar(ejercicio_id):
    _admin_required()
    ej = Ejercicio.query.get_or_404(ejercicio_id)
    if request.method == 'POST':
        ej.nombre = request.form.get('nombre', ej.nombre).strip()
        ej.grupo_muscular = request.form.get('grupo_muscular')
        ej.categoria = request.form.get('categoria')
        ej.descripcion = request.form.get('descripcion')
        ej.instrucciones = request.form.get('instrucciones')
        ej.imagen_url = request.form.get('imagen_url')
        ej.video_url = request.form.get('video_url')
        ej.es_precalentamiento = bool(request.form.get('es_precalentamiento'))
        db.session.commit()
        flash('Ejercicio actualizado', 'success')
        return redirect(url_for('exercises.index'))
    return render_template('exercises/form.html', ej=ej)


@exercises_bp.route('/<int:ejercicio_id>/eliminar', methods=['POST'])
@login_required
def eliminar(ejercicio_id):
    _admin_required()
    ej = Ejercicio.query.get_or_404(ejercicio_id)
    db.session.delete(ej)
    db.session.commit()
    flash('Ejercicio eliminado', 'info')
    return redirect(url_for('exercises.index'))
