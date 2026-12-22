# AGENTS.md

Guía para agentes/desarrolladores que trabajan en este repositorio.

## Stack

- Python 3.10+ / Flask 3
- PostgreSQL (producción) / SQLite (desarrollo y tests)
- SQLAlchemy + Flask-Migrate (Alembic)
- Autenticación propia en base de datos (Flask-Login + Werkzeug)
- Jinja2 + Bootstrap 5
- WeasyPrint (exportación de PDF)
- MercadoPago SDK (`mercadopago==3.6.0`) para Checkout Pro

## Comandos

```bash
# Entorno (primera vez)
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt

# Base de datos (SQLite por defecto; ver .env.example para PostgreSQL)
cp .env.example .env
./venv/bin/flask --app app.py db upgrade     # aplica migraciones
./venv/bin/flask --app app.py init-db        # alternativa: crea tablas sin migraciones
./venv/bin/flask --app app.py seed           # datos iniciales (roles, ejercicios, planes, entrenadores, admin)
./venv/bin/flask --app app.py recordatorios --dia 10

# Correr la aplicación
./venv/bin/flask --app app.py run --debug

# Calidad
./venv/bin/ruff check .                   # lint
./venv/bin/ruff check . --fix             # lint autofix
./venv/bin/python -m pytest -q            # tests

# Migraciones
./venv/bin/flask --app app.py db migrate -m "descripcion"
./venv/bin/flask --app app.py db upgrade
```

Usuario admin de seed: `admin@corpo.gym` / `admin1234`.

## Reglas de negocio clave

- Roles: `admin`, `entrenador` y `usuario`. El **entrenador** tiene acceso a **todo** el backoffice **excepto finanzas** por defecto. **Permisos por sección**: las secciones (dashboard, socios, entrenadores, planes, familias, rutinas, ejercicios, actividades, pagos, analítica) se mapean de endpoint a sección en `app/utils/permisos.py` y se exigen en un solo punto: `auth.routes.exigir_permiso_seccion` (`before_app_request`, solo staff → 403). Por rol: admin = todo, entrenador = todo salvo `pagos` y `analítica`; después manda la fila explícita de `usuario_secciones` y por último el default (`Usuario.puede_acceder(seccion)`). `puede_ver_finanzas()` = acceso a la sección `pagos`.
- **Usuarios y accesos** (`/admin/usuarios`, sidebar solo para el principal): **`ADMIN_PRINCIPAL`** (email en `.env`) identifica al admin principal — único que gestiona la página. Puede: crear cuentas de acceso (rol `entrenador`, contraseña temporal + cambio obligatorio), **otorgar/quitar admin solo a cuentas entrenador** (nunca a cuentas de socio: se rechaza con error), activar/desactivar cuentas staff y tildar los permisos por sección (solo se guardan las filas que difieren del default del rol; nadie edita sus propios permisos ni su rol). El admin principal siempre tiene acceso total.
- **No se muestra el correo en la UI** (ni en el topbar: usa `nombre_visible()`). El modelo `socix` tiene `nombre_mostrar`: **lo define el socio** desde su perfil (`/usuario/perfil`, formulario + cambio de contraseña); el admin solo lo ve en **solo lectura** en la ficha del socio. Para admin/entrenadores el `username` se forma con la inicial de cada palabra del nombre + apellido sin acentos (Marcelo Farah → `mfarah`, María Laura Modotti → `mlmodotti`) vía `generar_username()`.
- Planes: `2_dias`, `3_dias`, `completo`, `familiar`. Solo `completo` permite mezclar rutina + actividades grupales. El plan `familiar` **no se asigna desde el form de socio** (se excluye del combo); solo lo asigna el flujo de familia.
- **Plan Familiar — lo configura el SOCIO responsable desde `/pagos` (Mis pagos)**: checkbox *Soy responsable de pago familiar* → editor con buscador de socios (nombre/DNI), se agregan **mínimo 2 miembros además del responsable (3 socios en total)** y se elige el **plan de cada miembro** (2/3/completo, puede diferir entre miembros) y también el **plan propio del responsable** (fila "Vos": opcional, con opción *Solo responsable (solo pago)*). El monto se previsualiza en vivo (precios menos descuento, o con recargo si mora). Al guardar (`pagos.familia_guardar`): se crea/actualiza la `Familia`, el responsable queda con `es_responsable_pago=True` y **su plan propio** si lo eligió (entrena normal), o **plan Familiar** si dejó *solo pago* (`puede_rutina()` y `puede_inscribirse_actividades()` devuelven False en ese caso; su membresía se extiende con línea de monto 0 al pagar), y cada miembro queda con `id_familia` + su plan elegido (después elige rutina/actividad en `/usuario/plan` como cualquier socio). Validaciones: mínimo 2, sin repetidos, sin agregarse a sí mismo, no agregar socios de otra familia. El socio miembro ve en `/pagos` y `/usuario/plan` de quién es la familia y **no tiene botón de pago** (el responsable paga por todos). El admin lo ve en **`/admin/familias`** (responsable, miembros con su plan, cuota) y como columna/badge en `/admin/miembros`. Eliminar familia: los miembros conservan su plan; el responsable queda sin plan.
- **Recargo por mora**: los precios son válidos hasta el **día 10** (`MORA_DIA_LIMITE`). Desde el día 11: cada plan cobra **+$4000 por plan** (`MORA_RECARGO`) **y se pierde el descuento familiar** (-3000 por miembro deja de aplicar). Ejemplo (plan 2 días $40000): hasta el 10 → $37000 (40000-3000); desde el 11 → $44000 (40000+4000). Aplica igual en MercadoPago y en efectivo. `pagos_services.mora_aplica(fecha)`.
- **Cuota familiar**: total = Σ(cada miembro cobrable: `plan.precio` - 3000 si es antes del día 10, o + 4000 si es después) — el descuento sale de `familia.plan_familiar.descuento_familiar`, no del plan de cada miembro. Un solo `Pago` cubre a toda la familia: un `PagoDetalle` por miembro (montos) + una línea de monto 0 para el responsable (para que su membresía también se extienda).
- **Planes excluyentes**: si el plan no es `completo`, el socio **elige en `/usuario/plan`** entre *Rutina* o *Actividades grupales* (`socix.plan_orientacion_elegida`). Elegir *Rutina* da de baja sus inscripciones; elegir *grupal* pone `bloqueado_para_rutina=True`. Regla de negocio: no se puede crear rutina (`/rutinas/socix/<id>/nueva` y `asignar_rutina`) ni inscribirlo en actividades (`activities.socios`, `admin.inscribir_actividad`) si la elección lo impide. Los planes `completo` quedan en `mixto` y pueden tener ambas cosas.
- Si un socio de plan 2/3 días se inscribe en una actividad grupal, queda bloqueado para rutina (`bloqueado_para_rutina`).
- Nomenclatura DB: la tabla de socios es `socix` (clase Python `Miembro`) y las FK usan prefijo `id_` (`id_socix`, `id_plan`, `id_rol`, `id_rutina`, `id_ejercicio`, ...). Los nombres de rutas/URL y templates siguen hablando de `miembro` por compatibilidad de UI.
- Valores de entrenamiento: se normalizaron en la tabla `semanas` (`peso`, `series`, `repeticiones`). Cada `rutina_ejercicios` guarda hasta 4 FK (`id_semana_1..4` = las 4 semanas de progresión); ya no hay columnas inline `semana_N_*`.
- Las rutinas tienen N días configurables (`rutinas.dias_totales` + `rutina_dias`).
- Estructura de una rutina: **EC** = 3 ejercicios de entrada en calor fijos, a nivel rutina (`es_precalentamiento`, sin día) y se imprimen arriba; **días** con sus ejercicios; **Sostén** = 3 ejercicios de estiramiento fijos, a nivel rutina (`es_sosten`, sin día) que se aplican al final de cada día y se imprimen al cierre.
- Constructor de rutina de un socio: `/rutinas/socix/<id>/nueva` (acción **Crear rutina** en `/admin/miembros`; cancelar vuelve a `/admin/miembros`). Muestra un **banner con la ficha médica** (condiciones activas + contraindicaciones, alergias, medicamentos, apto físico y contacto de emergencia) y el **historial de rutinas anteriores**. Los días salen del plan del socio. Editar y Crear rutina son **secciones independientes** (el form del socio no lista rutinas). El menú "Rutinas" (`/rutinas/templates`) es solo **plantillas** (`es_template=True`); también se pueden asignar desde la ficha (`asignar_rutina`) clonando la plantilla y precargando la **semana 1**.
- Historial para administración: `/rutinas/socix/<id>` lista todas las rutinas del socio (activas y terminadas, con progreso y fechas) y se enlaza desde la acción **Rutinas** en `/admin/miembros`.
- Actividades grupales: cada una puede tener un **entrenador a cargo** (`actividades_grupales.id_entrenador`, campo en crear y editar). La acción **Socios** en `/actividades/` abre `/actividades/<id>/socios` para dar de alta y de baja socios (respeta la exclusividad del plan).
- Estados de rutina (`rutinas.estado`): `asignada` -> `en_proceso` -> `completa`. La clave de negocio es **(mes, número)** (`rutinas.mes`/`rutinas.numero`, `nombre` opcional): la primera rutina del socio toma el mes actual y nº 1, las siguientes mes+1 y n+1 (`Miembro.proxima_clave_rutina()`); se muestra con `rutina.etiqueta`. El socio **agrupa la vista por semana** en `/usuario/rutina/<id>/completar` y cierra cada ejercicio de cada semana con un check (`semanas.completada`). Los valores iniciales **no** cuentan como semana hecha; recién con todos los checks tildados `recalcular_estado()` marca `completa`, registra el histórico (`socix_rutinas_historial`) y el dashboard admin la lista para reasignar.
- Ficha médica: **la completa solo el socio** en `/usuario/ficha-medica` (condiciones, alergias, medicamentos, observaciones, contacto de emergencia y sus datos personales: fecha de nacimiento, dirección y teléfono). Es **obligatoria** después de cambiar la contraseña (guard en `auth.routes.forzar_cambio_password`) y no aplica a administradores. El admin la ve solo como **banner de lectura** y gestiona únicamente el **apto físico con fecha de vigencia**. El catálogo (`condiciones_medicas`) se siembra orientativo desde PAR-Q+.
- Entrenadores: CRUD en `/admin/entrenadores`. La especialidad es texto libre con sugerencias (`ESPECIALIDADES_SUGERIDAS` + valores ya cargados). Desde su ficha se marcan las **actividades a cargo** (o desde la actividad se elige el entrenador); el listado muestra la columna *Actividades*.
- Horarios de actividades (`activities/form.html`): editor por día con acciones **Agregar día / Agregar clase / Clonar día** (clona los horarios de otro día, sin cambiar el día destino). Los horarios se cargan en **formato 24 hs** (`HH:MM`, input de texto con autocompletado y validación antes de enviar; el JSON via `horarios_json` y el server valida `fin > inicio`).
- Vistas de actividades (admin, `/actividades/?vista=`): **lista**, **calendario** (grilla semanal) y **días** (columnas Lunes..Sábado con tarjetas arrastrables; el drop llama a `activities.mover_horario` con `X-CSRFToken` y actualiza `horarios.dia_semana`). La grilla semanal es el macro `partials/calendario_semanal.html` (reutilizado por el portal del socio en `/usuario/actividades`). El helper `app/utils/calendario.py` agrupa los horarios por día y calcula el rango de horas.
- Notificaciones: la **campanita del topbar** (solo admin) abre un dropdown con el previsualizado de las notificaciones que arma `inject_alertas` en `app/__init__.py` (`rutinas_completas_count` + lista `notificaciones` con título, detalle e icono: rutinas terminadas por reasignar y fichas médicas pendientes).
- Dashboard admin (`/admin/dashboard`): total de socios, membresías activas, socios nuevos del mes (por `miembros.fecha_inicio`), socios sin rutina activa, rutinas terminadas por reasignar, cumpleaños (`miembros.fecha_nacimiento`) y próximas clases grupales.
- **Tablero analítico** (`/admin/analitica`, sidebar *Analítica*): solo admin (`puede_ver_finanzas()`; el entrenador recibe 403). Histórico de **12 meses** con Chart.js (CDN) y un JSON embebido (`#datos-analitica`) que arma la vista: KPIs (socios activos, altas del mes, membresías al día/vencidas, inscripciones activas, rutinas activas, ingresos del mes con % vs mes anterior, ingresos 12m + ticket promedio), gráficos de **altas por mes**, **socios por plan**, **inscripciones por actividad (top 10)**, **estados de rutinas**, **rutinas creadas vs completadas por mes**, **ingresos por mes** y **medios de pago**, más tabla histórica mes a mes desglosada por método. Consultas en `admin.analitica()` (`extract`/`func` agrupando por mes); solo cuenta `pagos.estado='aprobado'` y rutinas `es_template=False`.
- Portal del socio: panel, completar rutina, actividades grupales y **reloj Tabata** (`/usuario/tabata`, JavaScript puro con beeps vía WebAudio).
- UI: barra lateral (`templates/partials/sidebar.html`) para admin y socio; íconos Bootstrap Icons. La home/login siguen usando `partials/navbar.html`.
- **Marca genérica (demo)**: los logos son SVG genéricos (`app/static/img/logo_largo.svg` 504×180 y `logo_corto.svg` 180×144: tarjeta blanca + borde/badge teal con mancuerna) y toda la UI usada muestra "Gimnasio" en lugar de una marca propia (títulos, PDFs, correos, `statement_descriptor` de MercadoPago). Para re-marcarlo: reemplazar los dos SVG y los textos "Gimnasio"/"GIMNASIO".
- Exportación siempre en PDF, en **A4 vertical** (fuente 9px, `table-layout: fixed`):
  - `/rutinas/<id>/export/usuario` -> copia del socio (con lo cargado por el entrenador).
  - `/rutinas/<id>/export/admin` -> copia completa para administración (EC, días y Sostén).
  - `/rutinas/<id>/export/vacia` -> planilla en blanco para completar a mano; cada día cierra con las 3 filas de Sostén como guía y el Sostén se detalla al final.
- Recordatorios de vencimiento: tarea idempotente por `(socix, anio, mes)`; se dispara el 1º de cada mes (scheduler) o vía CLI.
- Planes (`/admin/planes`): CRUD. `tipo_plan` define `permite_mezclar`/`orientacion` (solo `completo` mezcla). No se elimina un plan con socios; se desactiva.
- **Pagos y finanzas** (`/admin/pagos`): filtros por socio/mes/método/estado, tarjetas resumen (total cobrado del mes desglosado por método, deudores), form de cobro en efectivo/transferencia (prellenado con el precio del plan, con opción de monto personalizado para descuentos y checkbox *forzar* para duplicados), sección de **deudores** (membresía vencida) y **por vencer** (próximos 7 días), export **CSV** por mes, acción **anular** (revierte la extensión de membresía). Solo admin (entrenador no tiene acceso).
- **Pago online (MercadoPago Checkout Pro)**: el socio paga en `/pagos` (sidebar *Mis pagos*). Flujo: `POST /pagos/iniciar` crea una preferencia con `external_reference=pago-{id}` y redirige al checkout; `GET /pagos/resultado` (back_url) confirma contra la API; `POST /pagos/webhook/mercadopago` (CSRF-exempt) procesa notificaciones. Siempre se valida el monto contra lo esperado (discrepancia → estado `revision`). La extensión de membresía es idempotente. Config: `MP_ACCESS_TOKEN`, `MP_PUBLIC_KEY`, `MP_ENVIRONMENT`, `MP_WEBHOOK_SECRET` en `.env`; `APP_BASE_URL` arma las back_urls. El SDK es `mercadopago==3.6.0` (envuelto en `app/pagos/mercadopago.py` para poder mockear en tests).
- **Efectivo**: el admin registra cobros manuales desde `/admin/pagos/nuevo` (`pagos_services.pagar_efectivo()`); previene duplicado por (socio, período) salvo *forzar*; al aprobar extiende la membresía de cada miembro cubierto (individual o familia).
- **Auditoría**: tabla `auditoria` con evento automático vía SQLAlchemy (`after_insert/update/delete`) en `socix`, `usuarios`, `planes`, `pagos`, `pagos_detalles`, `familias`, `rutinas`, `actividades_grupales`, `horarios`, `entrenadores`. Guarda `tabla`, `accion`, `registro_id`, `datos_anteriores`/`datos_nuevos` (JSON), `id_usuario`, `username` (snapshot), `fecha`, `ip`. Nunca rompe la operación principal (todo envuelto en try/except). Los campos sensibles (`password_hash`) se excluyen del log.
- **Username**: `generar_username(nombre, apellido)` → iniciales de cada palabra del nombre + apellido sin acentos (`Marcelo Farah` → `mfarah`, `María Laura Modotti` → `mlmodotti`). Se usa al crear el acceso del socio (`_crear_usuario_socio`) y se regenera si el username anterior era el email.
- Acceso al portal: al crear/editar un socio con email y "Crear acceso", se genera una contraseña temporal, se crea el `Usuario` con `debe_cambiar_password=True` y se envían las credenciales por correo. En el primer ingreso se obliga a cambiarla (`/auth/cambiar-password`). El email del socio es opcional.
- Correo: `app/utils/email.py` usa `smtplib`. `config.py` acepta el esquema **`SMTP_*`** (`SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURE`, `SMTP_REQUIRE_TLS`, `SMTP_USER`, `SMTP_PASS`, `MAIL_FROM`) **o** el clásico `MAIL_*` (gana el primero que esté seteado). Si el host está vacío (desarrollo), el envío se registra en el log y la contraseña temporal se muestra al admin por flash. `NOTIFY_EMAIL` recibe copia (Bcc) de las credenciales de socios y el aviso cuando un socio termina su rutina (`enviar_notificacion`).
- Seed de demo: además de roles, planes, ejercicios, entrenadores y catálogo médico, crea **socios de ejemplo** (`SOCIOS_EJEMPLO`, DNI 41...46) con combinaciones de plan (2 días, 3 días, completo) y estado de rutina (completa, en_proceso, asignada, sin rutina). Idempotente por DNI.

## Estructura

```
app/
  __init__.py        factory + CLI
  extensions.py      db, migrate, login, csrf
  models.py          modelo de datos completo
  seed.py            datos iniciales
  main.py            home
  auth/              login/logout + cambio de contraseña
  admin/             backoffice (socios, planes, pagos, entrenadores, rutinas por socio)
  users/             portal del socio (rutina, actividades, Tabata, perfil)
  pagos/             pasarela MercadoPago + servicios de cobro
  routines/          constructor de plantillas + exportación PDF
  exercises/         diccionario de ejercicios
  activities/        actividades grupales
  utils/pdf.py       generación de PDF
  utils/email.py     envío de correo (smtplib)
  utils/permisos.py  secciones del backoffice + mapeo endpoint → sección
  scheduler/         APScheduler + job de recordatorios
  templates/         Jinja2 (partials/sidebar.html = barra lateral)
migrations/          Alembic
deploy/
  gimnasio.service       plantilla genérica (rutas placeholder, se sube a GitHub)
  gimnasio.service.local config real del servidor — gitignored vía `deploy/*.local`; no editar el dummy con rutas reales
tests/               pytest
```
