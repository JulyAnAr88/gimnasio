import os

import click
from flask import Flask

from app.extensions import csrf, db, login_manager, migrate
from config import config


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'default')

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.activities.routes import activities_bp
    from app.admin.routes import admin_bp
    from app.auth.routes import auth_bp
    from app.exercises.routes import exercises_bp
    from app.pagos.routes import pagos_bp
    from app.routines.routes import routines_bp
    from app.users.routes import users_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(users_bp, url_prefix='/usuario')
    app.register_blueprint(routines_bp, url_prefix='/rutinas')
    app.register_blueprint(exercises_bp, url_prefix='/ejercicios')
    app.register_blueprint(activities_bp, url_prefix='/actividades')
    app.register_blueprint(pagos_bp, url_prefix='/pagos')

    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    @app.context_processor
    def inject_alertas():
        """Notificaciones del backoffice (campanita del topbar)."""
        from flask import url_for
        from flask_login import current_user
        if not current_user.is_authenticated or not current_user.is_staff():
            return {}
        from app.models import Miembro, Rutina

        notificaciones = []

        completas = (Rutina.query
                     .filter_by(estado='completa', es_template=False)
                     .order_by(Rutina.fecha_completada.desc())
                     .all())
        for rutina in completas[:5]:
            if not rutina.miembro:
                continue
            notificaciones.append({
                'icono': 'bi-clipboard2-check',
                'color': 'success',
                'titulo': f'Rutina {rutina.etiqueta} terminada',
                'detalle': f'{rutina.miembro.nombre_completo()} · falta reasignar una nueva',
                'url': url_for('routines.historial_socix', socix_id=rutina.miembro.id),
            })
        if len(completas) > 5:
            notificaciones.append({
                'icono': 'bi-three-dots',
                'color': 'secondary',
                'titulo': f'Y {len(completas) - 5} rutina(s) más',
                'detalle': 'Terminadas esperando reasignación',
                'url': url_for('admin.dashboard') + '#rutinas-completas',
            })

        fichas_pendientes = Miembro.query.filter(Miembro.ficha_medica_completa.is_(False)).count()
        if fichas_pendientes:
            notificaciones.append({
                'icono': 'bi-heart-pulse',
                'color': 'warning',
                'titulo': f'{fichas_pendientes} ficha(s) médica(s) pendiente(s)',
                'detalle': 'El socio debe completarla en su portal',
                'url': url_for('admin.miembros'),
            })

        return {
            'rutinas_completas_count': len(completas),
            'notificaciones': notificaciones,
            'notificaciones_total': len(notificaciones),
        }

    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    _register_cli(app)

    if not app.config.get('TESTING') and os.environ.get('ENABLE_SCHEDULER') == '1':
        from app.scheduler import init_scheduler
        init_scheduler(app)

    return app


def _register_cli(app):
    @app.cli.command('init-db')
    def init_db():
        """Crea todas las tablas de la base de datos."""
        db.create_all()
        click.echo('Tablas creadas.')

    @app.cli.command('seed')
    def seed_command():
        """Carga datos iniciales (roles, planes, ejercicios, admin)."""
        from app.seed import seed
        seed()
        click.echo('Datos iniciales cargados.')

    @app.cli.command('recordatorios')
    @click.option('--dia', default=10, help='Dia objetivo de vencimiento')
    @click.option('--mes', default=None, type=int, help='Mes a procesar')
    def recordatorios(dia, mes):
        """Genera los recordatorios de vencimiento."""
        from app.scheduler.jobs import generar_recordatorios_vencimiento
        n = generar_recordatorios_vencimiento(dia_objetivo=dia, forzar_mes=mes)
        click.echo(f'Recordatorios generados: {n}')
