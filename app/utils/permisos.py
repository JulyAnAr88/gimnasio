"""Secciones del backoffice y mapeo endpoint -> sección.

Permite exigir permisos por sección (solo a usuarios staff) desde un único
lugar: `app/auth/routes.py::exigir_permiso_seccion`.
"""

# (clave, etiqueta, icono Bootstrap) — el orden define el orden en la UI.
# 'usuarios' no se lista: su acceso lo define únicamente ADMIN_PRINCIPAL.
SECCIONES = [
    ('dashboard', 'Panel', 'bi-speedometer2'),
    ('socios', 'Socios', 'bi-people'),
    ('entrenadores', 'Entrenadores', 'bi-person-badge'),
    ('planes', 'Planes', 'bi-card-checklist'),
    ('familias', 'Familias', 'bi-house-heart'),
    ('rutinas', 'Rutinas', 'bi-clipboard2-pulse'),
    ('ejercicios', 'Ejercicios', 'bi-activity'),
    ('actividades', 'Actividades', 'bi-calendar-event'),
    ('pagos', 'Pagos y finanzas', 'bi-cash-coin'),
    ('analitica', 'Analítica', 'bi-graph-up'),
]

# Secciones que un entrenador NO ve por defecto (es finanzas).
SECCIONES_SIN_FINANZAS = ('pagos', 'analitica')

_SECCION_POR_ENDPOINT = {
    # Panel
    'admin.dashboard': 'dashboard',
    # Socios
    'admin.miembros': 'socios',
    'admin.nuevo_miembro': 'socios',
    'admin.editar_miembro': 'socios',
    'admin.invitar_miembro': 'socios',
    'admin.inscribir_actividad': 'socios',
    'admin.export_planilla_vacia': 'socios',
    # Entrenadores
    'admin.entrenadores': 'entrenadores',
    'admin.nuevo_entrenador': 'entrenadores',
    'admin.editar_entrenador': 'entrenadores',
    'admin.eliminar_entrenador': 'entrenadores',
    # Planes
    'admin.planes': 'planes',
    'admin.nuevo_plan': 'planes',
    'admin.editar_plan': 'planes',
    'admin.eliminar_plan': 'planes',
    # Familias
    'admin.familias': 'familias',
    # Rutinas (desde admin)
    'admin.asignar_rutina': 'rutinas',
    'routines.index': 'rutinas',
    'routines.templates': 'rutinas',
    'routines.nueva': 'rutinas',
    'routines.nueva_para_socix': 'rutinas',
    'routines.editar': 'rutinas',
    'routines.eliminar': 'rutinas',
    'routines.historial_socix': 'rutinas',
    'routines.detalle': 'rutinas',
    'routines.export_pdf_usuario': 'rutinas',
    'routines.export_pdf_admin': 'rutinas',
    'routines.export_pdf_vacia': 'rutinas',
    # Finanzas
    'admin.pagos': 'pagos',
    'admin.nuevo_pago': 'pagos',
    'admin.anular_pago': 'pagos',
    'admin.export_pagos_csv': 'pagos',
    'admin.analitica': 'analitica',
    # Usuarios y accesos (solo admin principal; igual se exige en la ruta)
    'admin.usuarios': 'usuarios',
    'admin.usuario_crear': 'usuarios',
    'admin.usuario_permisos': 'usuarios',
    'admin.usuario_rol': 'usuarios',
    'admin.usuario_activo': 'usuarios',
}

_PREFIJOS = (
    ('exercises.', 'ejercicios'),
    ('activities.', 'actividades'),
)


def seccion_de_endpoint(endpoint):
    """Devuelve la sección que exige un endpoint, o None si no restringe.

    Para usuarios no staff (socios) la verificación no aplica: el llamador
    decide (solo se exige a staff).
    """
    if not endpoint:
        return None
    seccion = _SECCION_POR_ENDPOINT.get(endpoint)
    if seccion:
        return seccion
    for prefijo, seccion in _PREFIJOS:
        if endpoint.startswith(prefijo):
            return seccion
    return None
