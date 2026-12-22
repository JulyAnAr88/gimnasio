"""Lógica de cálculo de cuotas, familias y aplicación de pagos.

Reglas de negocio:
- Recargo por mora: si el pago se registra pasados los primeros `MORA_DIA_LIMITE`
  días del mes (p.ej. día 10), cada plan cobra un recargo fijo (`MORA_RECARGO`,
  p.ej. 4000) **por cada plan** incluido en el cobro.
- Plan familiar: el plan familiar (`planes.descuento_familiar`, p.ej. 3000) aplica
  un descuento **por cada miembro** sobre su `plan.precio`, pero **solo hasta el
  día límite**: pasados los 10 se pierde el descuento además del recargo.
  Ejemplo: plan 2 días ($40000) hasta el 10 → $37000; desde el 11 → $44000.
- Un solo pago familiar cubre a todos los miembros: cada uno genera un
  `PagoDetalle` con su monto, plan y vencimiento individual. El responsable
  genera una línea de monto 0 (para que su membresía también se extienda).
- El plan familiar requiere mínimo 3 socios: el responsable + al menos 2 miembros.
"""
from datetime import date
from decimal import Decimal

from flask import current_app

from app.extensions import db
from app.models import Familia, Pago, PagoDetalle, Plan


def mora_aplica(fecha=None):
    """True si el pago cae después del día límite (p.ej. día > 10)."""
    fecha = fecha or date.today()
    limite = current_app.config.get('MORA_DIA_LIMITE', 10)
    return fecha.day > limite


def recargo_mora():
    return Decimal(str(current_app.config.get('MORA_RECARGO', 4000)))


def descuento_familiar_de(familia):
    """Descuento del plan familiar (por miembro), p.ej. 3000."""
    if familia and familia.plan_familiar:
        return Decimal(str(familia.plan_familiar.descuento_familiar or 0))
    return Decimal('0')


def cuota_familia(familia, fecha=None):
    """Calcula la cuota de una familia.

    Devuelve (total, lineas). Cada línea: miembro, monto, base, recargo,
    descuento, plan. Incluye una línea de monto 0 para el responsable (cubre
    su membresía sin sumar al total).
    """
    fecha = fecha or date.today()
    en_mora = mora_aplica(fecha)
    recargo = recargo_mora() if en_mora else Decimal('0')
    descuento = descuento_familiar_de(familia)
    lineas = []
    total = Decimal('0')
    for m in familia.miembros_cobrables():
        base = Decimal(str(m.plan.precio))
        if en_mora:
            # Post-día límite: recargo por plan y se pierde el descuento familiar.
            monto = base + recargo
            desc = Decimal('0')
        else:
            monto = max(base - descuento, Decimal('0'))
            desc = descuento
        lineas.append({
            'miembro': m,
            'monto': monto,
            'base': base,
            'recargo': recargo if en_mora else Decimal('0'),
            'descuento': desc,
            'plan': m.plan,
        })
        total += monto
    # Línea del responsable (monto 0): su membresía se extiende al pagar.
    resp = familia.responsable
    if resp and all(linea['miembro'].id != resp.id for linea in lineas):
        lineas.append({
            'miembro': resp,
            'monto': Decimal('0'),
            'base': Decimal('0'),
            'recargo': Decimal('0'),
            'descuento': Decimal('0'),
            'plan': resp.plan,
        })
    return total, lineas


def cuota_solo(miembro, fecha=None):
    """Cuota de un socio individual (no familiar): precio + recargo si mora."""
    fecha = fecha or date.today()
    recargo = recargo_mora() if mora_aplica(fecha) else Decimal('0')
    base = Decimal(str(miembro.plan.precio)) if miembro.plan else Decimal('0')
    monto = base + recargo
    # Devuelve lista de líneas, igual que cuota_familia (crear_pago_desde_lineas
    # espera una lista; antes devolvía un dict y rompía con KeyError: 0).
    return monto, [{
        'miembro': miembro,
        'monto': monto,
        'base': base,
        'recargo': recargo,
        'descuento': Decimal('0'),
        'plan': miembro.plan,
    }]


def periodo_actual(fecha=None):
    fecha = fecha or date.today()
    return fecha.strftime('%Y-%m')


# ---------------------------------------------------------------------------
# Gestión de la familia (la configura el socio responsable desde /pagos)
# ---------------------------------------------------------------------------
MINIMO_MIEMBROS_FAMILIA = 2  # además del responsable -> 3 socios en total


def guardar_familia(responsable, miembros_data, nombre=None, responsable_plan=None):
    """Crea o actualiza la familia del responsable.

    `miembros_data`: lista de {'miembro': Miembro, 'plan': Plan} (los miembros
    elegidos con su plan individual). `responsable_plan`: plan propio del
    responsable (opcional; si es None o familiar queda como "solo pago").
    Devuelve (familia, errores).
    """
    errores = []
    if len(miembros_data) < MINIMO_MIEMBROS_FAMILIA:
        errores.append(
            f'El plan familiar requiere al menos {MINIMO_MIEMBROS_FAMILIA} miembros '
            f'además del responsable (3 socios en total).')
    ids = [d['miembro'].id for d in miembros_data]
    if len(ids) != len(set(ids)):
        errores.append('Hay miembros repetidos en la selección.')
    if responsable.id in ids:
        errores.append('No podés agregarte a vos mismo como miembro.')
    for d in miembros_data:
        m, plan = d['miembro'], d['plan']
        if plan.es_familiar():
            errores.append(f'{m.nombre_completo()}: el plan familiar no puede asignarse como plan de entrenamiento.')
            continue
        if m.id_familia and (not m.familia or m.familia.id_responsable != responsable.id):
            errores.append(f'{m.nombre_completo()} ya pertenece a otra familia.')
        elif m.es_responsable_pago and m.id != responsable.id:
            errores.append(f'{m.nombre_completo()} ya es responsable de pago de otra familia.')
    if errores:
        return None, errores

    plan_familiar = Plan.query.filter_by(tipo_plan='familiar', activo=True).first()
    if not plan_familiar:
        return None, ['No existe el Plan Familiar (ejecutá el seed).']

    familia = responsable.familia
    if familia is None:
        familia = Familia(
            nombre=nombre or f'Familia {responsable.apellido}',
            id_responsable=responsable.id,
            id_plan_familiar=plan_familiar.id,
        )
        db.session.add(familia)
        db.session.flush()

    if nombre:
        familia.nombre = nombre
    familia.id_plan_familiar = plan_familiar.id

    # Miembros que salen de la familia (conservan su plan individual)
    nuevos_ids = set(ids)
    for m in list(familia.miembros):
        if m.id == responsable.id:
            continue
        if m.id not in nuevos_ids:
            m.id_familia = None
            m.es_responsable_pago = False
            m.aplicar_regla_exclusion()

    # Alta/actualización de miembros elegidos (cada uno con su plan)
    for d in miembros_data:
        m, plan = d['miembro'], d['plan']
        m.id_familia = familia.id
        m.es_responsable_pago = False
        m.id_plan = plan.id
        m.aplicar_regla_exclusion()

    # Responsable: plan propio si lo eligió, si no queda "solo pago"
    # con el plan familiar (no entrena).
    responsable.id_familia = familia.id
    responsable.es_responsable_pago = True
    if responsable_plan is not None and not responsable_plan.es_familiar():
        responsable.id_plan = responsable_plan.id
    else:
        responsable.id_plan = plan_familiar.id
    responsable.aplicar_regla_exclusion()

    db.session.commit()
    return familia, []


def eliminar_familia(familia):
    """Disuelve la familia. Los miembros conservan su plan; el responsable
    queda sin plan (pierde el plan familiar)."""
    for m in list(familia.miembros):
        m.id_familia = None
        m.es_responsable_pago = False
        m.aplicar_regla_exclusion()
    resp = familia.responsable
    if resp:
        resp.id_plan = None
    db.session.flush()
    db.session.delete(familia)
    db.session.commit()


# ---------------------------------------------------------------------------
# Pagos
# ---------------------------------------------------------------------------
def aplicar_pago_aprobado(pago):
    """Extiende la membresía de todos los miembros cubiertos por `pago`.

    Idempotente: si el pago ya está aprobado no vuelve a extender.
    """
    if pago.estado == 'aprobado':
        return pago
    pago.estado = 'aprobado'
    fecha = pago.fecha_pago
    for det in pago.detalles:
        m = det.miembro
        if not m or not det.plan:
            continue
        nueva = m.extender_membresia(det.plan.duracion_dias, desde=fecha)
        det.vencimiento_generado = nueva
    db.session.commit()
    return pago


def crear_pago_desde_lineas(miembro_pagador, lineas, metodo, fecha=None,
                            concepto=None, observaciones=None, id_usuario=None,
                            periodo=None):
    """Crea un `Pago` (con sus `PagoDetalle`) a partir de líneas de cuota.

    `lineas` es la lista devuelta por cuota_familia/cuota_solo.
    """
    fecha = fecha or date.today()
    total = sum(linea['monto'] for linea in lineas)
    pago = Pago(
        id_socix=miembro_pagador.id,
        monto=total,
        fecha_pago=fecha,
        concepto=concepto or f'Cuota {periodo or periodo_actual(fecha)}',
        estado='pendiente',
        metodo=metodo,
        periodo=periodo or periodo_actual(fecha),
        observaciones=observaciones,
        id_usuario_registro=id_usuario,
    )
    db.session.add(pago)
    db.session.flush()
    for linea in lineas:
        det = PagoDetalle(
            id_pago=pago.id,
            id_socix=linea['miembro'].id,
            monto=linea['monto'],
            periodo=pago.periodo,
            id_plan=linea['plan'].id if linea['plan'] else None,
            recargo_mora=linea['recargo'],
            descuento_familiar=linea['descuento'],
        )
        db.session.add(det)
    db.session.commit()
    return pago


def pagar_efectivo(miembro_pagador, lineas, fecha=None, concepto=None,
                   observaciones=None, id_usuario=None, periodo=None):
    """Registra un pago aprobado en efectivo (o transferencia) y extiende membresías."""
    pago = crear_pago_desde_lineas(
        miembro_pagador, lineas, metodo='efectivo', fecha=fecha,
        concepto=concepto, observaciones=observaciones,
        id_usuario=id_usuario, periodo=periodo,
    )
    return aplicar_pago_aprobado(pago)


def anular_pago(pago):
    """Anula un pago y revierte las extensiones de membresía que generó."""
    if pago.estado != 'aprobado':
        pago.estado = 'cancelado'
        db.session.commit()
        return pago
    for det in pago.detalles:
        m = det.miembro
        if m and det.vencimiento_generado and det.plan:
            m.revertir_membresia(det.plan.duracion_dias, hasta=det.vencimiento_generado)
    pago.estado = 'cancelado'
    db.session.commit()
    return pago


def proximos_periodos(miembro, cantidad=3):
    """Lista de períodos (YYYY-MM) a pagar para un socio."""
    hoy = date.today()
    periodos = []
    ultimo = (db.session.query(Pago.periodo)
              .join(PagoDetalle, PagoDetalle.id_pago == Pago.id)
              .filter(PagoDetalle.id_socix == miembro.id,
                      Pago.estado == 'aprobado',
                      Pago.periodo.isnot(None))
              .order_by(Pago.periodo.desc())
              .first())
    if ultimo and ultimo[0] >= periodo_actual(hoy):
        y, m = map(int, ultimo[0].split('-'))
        m += 1
        if m > 12:
            m = 1
            y += 1
        siguiente = date(y, m, 1)
    else:
        siguiente = date(hoy.year, hoy.month, 1)
    for _ in range(cantidad):
        periodos.append(siguiente.strftime('%Y-%m'))
        m = siguiente.month + 1
        y = siguiente.year
        if m > 12:
            m = 1
            y += 1
        siguiente = date(y, m, 1)
    return periodos
