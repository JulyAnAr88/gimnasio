import pytest

from app import create_app
from app.extensions import db as _db
from app.models import Ejercicio, Plan, Rol, Usuario


@pytest.fixture
def app():
    app = create_app('testing')
    with app.app_context():
        _db.create_all()
        _seed_minimo()
        yield app
        _db.session.remove()
        _db.drop_all()


def _seed_minimo():
    admin_rol = Rol(nombre='admin')
    user_rol = Rol(nombre='usuario')
    entrenador_rol = Rol(nombre='entrenador')
    _db.session.add_all([admin_rol, user_rol, entrenador_rol])
    _db.session.commit()
    admin = Usuario(email='admin@test.com', username='admin', id_rol=admin_rol.id, activo=True)
    admin.set_password('admin1234')
    _db.session.add(admin)
    _db.session.add(Plan(nombre='Completo', tipo_plan='completo', dias_rutina=3,
                         permite_mezclar=True, orientacion='mixto', precio=1000, duracion_dias=30))
    _db.session.add(Plan(nombre='Plan 2 días', tipo_plan='2_dias', dias_rutina=2,
                         permite_mezclar=False, orientacion='rutina', precio=800, duracion_dias=30))
    _db.session.add(Plan(nombre='Plan 3 días', tipo_plan='3_dias', dias_rutina=3,
                         permite_mezclar=False, orientacion='rutina', precio=900, duracion_dias=30))
    _db.session.add(Plan(nombre='Plan Familiar', tipo_plan='familiar', dias_rutina=0,
                         permite_mezclar=True, orientacion='mixto', precio=0,
                         duracion_dias=30, descuento_familiar=3000))
    _db.session.add(Ejercicio(nombre='Sentadilla', grupo_muscular='Piernas'))
    _db.session.add(Ejercicio(nombre='Press banca', grupo_muscular='Pecho'))
    _db.session.commit()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin_client(client):
    client.post('/auth/login', data={'email': 'admin@test.com', 'password': 'admin1234'})
    return client
