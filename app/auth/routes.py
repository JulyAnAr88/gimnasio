from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import Usuario
from app.utils.permisos import seccion_de_endpoint

auth_bp = Blueprint('auth', __name__)


@auth_bp.before_app_request
def forzar_cambio_password():
    """Obliga al cambio de contraseña y a completar la ficha médica inicial."""
    if not current_user.is_authenticated:
        return
    if getattr(current_user, 'debe_cambiar_password', False):
        endpoints_libres = {'auth.cambiar_password', 'auth.logout', 'static'}
        if request.endpoint not in endpoints_libres:
            flash('Por seguridad, configurá tu nueva contraseña.', 'info')
            return redirect(url_for('auth.cambiar_password'))
        return
    # Solo el socio completa su ficha médica (no administradores).
    if current_user.is_user() and current_user.miembro \
            and not current_user.miembro.ficha_medica_completa:
        endpoints_libres = {'users.ficha_medica', 'auth.logout', 'static'}
        if request.endpoint not in endpoints_libres:
            flash('Antes de continuar, completá tu ficha médica.', 'info')
            return redirect(url_for('users.ficha_medica'))


@auth_bp.before_app_request
def exigir_permiso_seccion():
    """Bloquea (403) a staff sin permiso sobre la sección del endpoint.

    La sección la define `admin.ADMIN_PRINCIPAL` para 'usuarios' y el rol /
    la tabla `usuario_secciones` para el resto.
    """
    if not current_user.is_authenticated or not current_user.is_staff():
        return
    if request.endpoint in (None, 'static'):
        return
    seccion = seccion_de_endpoint(request.endpoint)
    if seccion and not current_user.puede_acceder(seccion):
        abort(403)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.is_staff():
            return redirect(url_for('admin.dashboard'))
        return redirect(url_for('users.dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = Usuario.query.filter_by(email=email).first()

        if user and user.activo and check_password_hash(user.password_hash, password):
            login_user(user)
            flash('Bienvenido/a', 'success')
            if user.debe_cambiar_password:
                flash('Es tu primer ingreso: configurá tu contraseña.', 'info')
                return redirect(url_for('auth.cambiar_password'))
            next_page = request.args.get('next')
            if next_page and next_page.startswith('/'):
                return redirect(next_page)
            if user.is_staff():
                return redirect(url_for('admin.dashboard'))
            return redirect(url_for('users.dashboard'))
        flash('Credenciales incorrectas o usuario inactivo', 'danger')

    return render_template('auth/login.html')


@auth_bp.route('/cambiar-password', methods=['GET', 'POST'])
@login_required
def cambiar_password():
    if request.method == 'POST':
        actual = request.form.get('password_actual', '')
        nueva = request.form.get('password_nueva', '')
        confirmar = request.form.get('password_confirmar', '')
        if not current_user.check_password(actual):
            flash('La contraseña actual es incorrecta.', 'danger')
        elif len(nueva) < 8:
            flash('La nueva contraseña debe tener al menos 8 caracteres.', 'danger')
        elif nueva != confirmar:
            flash('Las contraseñas no coinciden.', 'danger')
        else:
            current_user.set_password(nueva)
            current_user.debe_cambiar_password = False
            db.session.commit()
            flash('Contraseña actualizada correctamente.', 'success')
            if current_user.is_staff():
                return redirect(url_for('admin.dashboard'))
            return redirect(url_for('users.perfil'))
    return render_template('auth/cambiar_password.html')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Sesión cerrada', 'info')
    return redirect(url_for('main.index'))
