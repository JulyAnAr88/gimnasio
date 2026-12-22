import logging
from datetime import date

from app.extensions import db
from app.models import Miembro, RecordatorioVencimiento

logger = logging.getLogger(__name__)


def generar_recordatorios_vencimiento(dia_objetivo=10, forzar_mes=None):
    """Genera recordatorios para socios cuya membresía vence el dia_objetivo del mes.

    Idempotente por (id_socix, anio, mes).
    """
    hoy = date.today()
    anio = hoy.year
    mes = forzar_mes or hoy.month

    miembros = Miembro.query.filter_by(estado_membresia='activa').all()
    generados = 0
    for m in miembros:
        venc = m.fecha_vencimiento_membresia
        if not venc:
            continue
        if venc.year == anio and venc.month == mes and venc.day == dia_objetivo:
            existe = RecordatorioVencimiento.query.filter_by(
                id_socix=m.id, anio=anio, mes=mes
            ).first()
            if existe:
                continue
            rec = RecordatorioVencimiento(
                id_socix=m.id,
                anio=anio,
                mes=mes,
                dia_notificado=dia_objetivo,
                canal='dashboard',
                enviado=True,
            )
            db.session.add(rec)
            generados += 1

    db.session.commit()
    logger.info('Recordatorios generados: %s', generados)
    return generados
