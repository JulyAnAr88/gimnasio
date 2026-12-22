"""Agrupación de horarios por día de la semana (vistas tipo calendario)."""
from app.models import ActividadGrupal

DIAS_SEMANA = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']


def clases_por_dia(actividades=None):
    """Agrupa los horarios activos por día de la semana (ordenados por hora)."""
    if actividades is None:
        actividades = ActividadGrupal.query.order_by(ActividadGrupal.nombre).all()
    grupos = {dia: [] for dia in DIAS_SEMANA}
    for a in actividades:
        for h in sorted(a.horarios, key=lambda x: (x.hora_inicio, x.orden)):
            if h.activa and h.dia_semana in grupos:
                grupos[h.dia_semana].append({'actividad': a, 'horario': h})
    return grupos


def rango_horas(grupos):
    """Horas visibles en el calendario (de una hora antes a dos después)."""
    horas = [item['horario'].hora_inicio.hour for lst in grupos.values() for item in lst]
    if not horas:
        return list(range(8, 22))
    inicio = max(0, min(min(horas) - 1, 20))
    fin = max(min(max(horas) + 2, 23), inicio + 6)
    return list(range(inicio, fin + 1))
