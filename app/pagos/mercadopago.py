"""Wrapper del SDK oficial de MercadoPago (Checkout Pro).

Se encapsulan las llamadas al API para poder mockearlas en tests.
"""
import mercadopago
from flask import current_app


def _sdk():
    token = current_app.config.get('MP_ACCESS_TOKEN', '')
    if not token:
        raise RuntimeError('MP_ACCESS_TOKEN no está configurado.')
    return mercadopago.SDK(token)


def crear_preferencia(items, payer=None, back_urls=None, notification_url=None,
                      external_reference=None, statement_descriptor=None,
                      metadata=None):
    """Crea una preferencia de Checkout Pro y devuelve la respuesta del API.

    `items`: lista de dicts con title, quantity, unit_price, currency_id.
    """
    data = {
        'items': items,
        'auto_return': 'approved',
        'back_urls': back_urls or {},
        'notification_url': notification_url,
        'external_reference': external_reference,
        'statement_descriptor': statement_descriptor or 'GIMNASIO',
        'metadata': metadata or {},
    }
    if payer:
        data['payer'] = payer
    resultado = _sdk().preference().create(data)
    return resultado['response']


def obtener_pago(payment_id):
    """Obtiene un pago por su id desde la API de MercadoPago."""
    resultado = _sdk().payment().get(str(payment_id))
    return resultado['response']


def init_point(preferencia):
    """URL de checkout según el entorno (sandbox o producción)."""
    if current_app.config.get('MP_ENVIRONMENT', 'sandbox') == 'sandbox':
        return preferencia.get('sandbox_init_point') or preferencia.get('init_point')
    return preferencia.get('init_point')
