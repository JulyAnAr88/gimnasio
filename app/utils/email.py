import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

logger = logging.getLogger(__name__)


def _destino_aviso():
    """Direccion de avisos operativos (NOTIFY_EMAIL), vacia si no esta configurada."""
    return (current_app.config.get('NOTIFY_EMAIL') or '').strip()


def enviar_notificacion(asunto, cuerpo_texto, cuerpo_html=None):
    """Aviso operativo a NOTIFY_EMAIL (el dueño del gimnasio).

    Devuelve True si se envio; False si no esta configurado o fallo.
    """
    destino = _destino_aviso()
    if not destino:
        logger.info('NOTIFY_EMAIL sin configurar: aviso "%s" no enviado.', asunto)
        return False
    return enviar_email(destino, asunto, cuerpo_texto, cuerpo_html)


def enviar_email(destinatario, asunto, cuerpo_texto, cuerpo_html=None, copia=None):
    """Envia un correo. Si MAIL_SERVER no esta configurado, solo lo registra.

    `copia` (opcional) se agrega como Bcc para no revelar al destinatario.
    Devuelve True si se envio, False si no (sin configurar o error).
    """
    app = current_app
    remitente = app.config['MAIL_DEFAULT_SENDER']
    if not app.config.get('MAIL_SERVER'):
        logger.warning('MAIL_SERVER sin configurar: correo a %s NO enviado.\nAsunto: %s\n%s',
                       destinatario, asunto, cuerpo_texto)
        return False

    msg = EmailMessage()
    msg['Subject'] = asunto
    msg['From'] = remitente
    msg['To'] = destinatario
    if copia:
        direcciones = copia if isinstance(copia, (list, tuple)) else [copia]
        msg['Bcc'] = [d.strip() for d in direcciones if (d or '').strip()]
    msg.set_content(cuerpo_texto)
    if cuerpo_html:
        msg.add_alternative(cuerpo_html, subtype='html')

    try:
        if app.config.get('MAIL_USE_SSL'):
            with smtplib.SMTP_SSL(app.config['MAIL_SERVER'], app.config['MAIL_PORT'], timeout=15) as server:
                _autenticar_y_enviar(server, app, msg)
        else:
            with smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT'], timeout=15) as server:
                if app.config.get('MAIL_USE_TLS'):
                    server.starttls()
                _autenticar_y_enviar(server, app, msg)
        return True
    except Exception:
        logger.exception('Error enviando correo a %s', destinatario)
        return False


def _autenticar_y_enviar(server, app, msg):
    if app.config.get('MAIL_USERNAME'):
        server.login(app.config['MAIL_USERNAME'], app.config['MAIL_PASSWORD'])
    server.send_message(msg)


def enviar_credenciales_socio(usuario, password_temporal):
    base_url = (current_app.config.get('APP_BASE_URL') or '').rstrip('/')
    login_url = f'{base_url}/auth/login'
    nombre = usuario.miembro.nombre_completo() if usuario.miembro else usuario.email
    asunto = 'Tus credenciales de acceso - Gimnasio'
    texto = (
        f'Hola {nombre}:\n\n'
        'Te creamos el acceso al portal de Gimnasio.\n\n'
        f'Usuario: {usuario.email}\n'
        f'Contrasena temporal: {password_temporal}\n\n'
        f'Ingresa en {login_url}. Por seguridad, el sistema te pedira '
        'cambiar la contrasena en tu primer ingreso.\n\n'
        'Equipo Gimnasio'
    )
    html = (
        f'<p>Hola <strong>{nombre}</strong>:</p>'
        '<p>Te creamos el acceso al portal de <strong>Gimnasio</strong>.</p>'
        '<ul>'
        f'<li><strong>Usuario:</strong> {usuario.email}</li>'
        f'<li><strong>Contrasena temporal:</strong> {password_temporal}</li>'
        '</ul>'
        f'<p>Ingresa en <a href="{login_url}">{login_url}</a>. '
        'Por seguridad, el sistema te pedira cambiar la contrasena en tu primer ingreso.</p>'
        '<p>Equipo Gimnasio</p>'
    )
    return enviar_email(usuario.email, asunto, texto, html, copia=_destino_aviso())
