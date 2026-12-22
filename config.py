import os

from dotenv import load_dotenv
from sqlalchemy.pool import StaticPool

load_dotenv()


def _flag(valor, default=False):
    """Interpreta flags de entorno: 1/true/yes/on -> True; vacio u otro -> default."""
    if valor is None:
        return default
    return str(valor).strip().lower() in ('1', 'true', 'yes', 'on', 'si', 'sí')


def _primero(*nombres):
    """Primer valor de entorno presente (permite el esquema SMTP_* o el MAIL_*)."""
    for nombre in nombres:
        valor = os.environ.get(nombre)
        if valor not in (None, ''):
            return valor
    return None


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-key-change'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///gimnasio.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER') or 'app/static/uploads'
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024

    APP_BASE_URL = os.environ.get('APP_BASE_URL') or 'http://localhost:5000'

    # Correo: aceptan el esquema SMTP_* (SMTP_HOST, SMTP_PORT, SMTP_SECURE,
    # SMTP_REQUIRE_TLS, SMTP_USER, SMTP_PASS, MAIL_FROM) o el MAIL_* clasico.
    MAIL_SERVER = _primero('SMTP_HOST', 'MAIL_SERVER')
    MAIL_PORT = int(_primero('SMTP_PORT', 'MAIL_PORT') or 587)
    MAIL_USE_TLS = _flag(_primero('SMTP_REQUIRE_TLS', 'MAIL_USE_TLS'), default=True)
    MAIL_USE_SSL = _flag(_primero('SMTP_SECURE', 'MAIL_USE_SSL'), default=False)
    MAIL_USERNAME = _primero('SMTP_USER', 'MAIL_USERNAME')
    MAIL_PASSWORD = _primero('SMTP_PASS', 'MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = (_primero('MAIL_FROM', 'MAIL_DEFAULT_SENDER')
                           or 'Gimnasio <no-reply@gimnasio.local>')
    # Copia de avisos operativos (credenciales de socios, rutinas terminadas).
    NOTIFY_EMAIL = _primero('NOTIFY_EMAIL')

    # Admin principal: el único que gestiona permisos de acceso del backoffice
    # (puede otorgar admin a usuarios entrenador, nunca a socios).
    ADMIN_PRINCIPAL = (os.environ.get('ADMIN_PRINCIPAL') or '').strip()

    # MercadoPago (Checkout Pro)
    MP_ACCESS_TOKEN = os.environ.get('MP_ACCESS_TOKEN') or ''
    MP_PUBLIC_KEY = os.environ.get('MP_PUBLIC_KEY') or ''
    MP_ENVIRONMENT = (os.environ.get('MP_ENVIRONMENT') or 'sandbox').strip().lower()
    MP_WEBHOOK_SECRET = os.environ.get('MP_WEBHOOK_SECRET') or ''
    MP_CURRENCY = os.environ.get('MP_CURRENCY') or 'ARS'

    # Reglas de precio de la cuota
    MORA_DIA_LIMITE = int(os.environ.get('MORA_DIA_LIMITE') or 10)
    MORA_RECARGO = float(os.environ.get('MORA_RECARGO') or 4000)


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    SQLALCHEMY_ENGINE_OPTIONS = {'poolclass': StaticPool, 'connect_args': {'check_same_thread': False}}


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig,
}
