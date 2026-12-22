import logging

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)

scheduler = None


def init_scheduler(app):
    global scheduler
    if scheduler is not None:
        return scheduler

    from app.scheduler.jobs import generar_recordatorios_vencimiento

    scheduler = BackgroundScheduler(daemon=True)
    # Se ejecuta el primer dia de cada mes a las 08:00
    scheduler.add_job(
        generar_recordatorios_vencimiento,
        'cron',
        day=1,
        hour=8,
        minute=0,
        id='recordatorios_vencimiento',
        replace_existing=True,
    )
    scheduler.start()
    logger.info('Scheduler iniciado')
    return scheduler
