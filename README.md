# Tu Gym — Aplicación de Gestión

Aplicación web para la gestión de un gimnasio: socios, membresías, pagos,
diccionario de ejercicios, rutinas con exportación a PDF y actividades grupales.

## Características

- **Autenticación propia** en base de datos con roles `admin` y `usuario`.
- **Acceso al portal**: al cargar el email del socio se envían credenciales por correo
  (contraseña temporal) y se fuerza el cambio en el primer ingreso.
- **Interfaz con barra lateral** e íconos (Bootstrap Icons) para admin y socio.
- **Backoffice**: socios, planes (CRUD), pagos, entrenadores (CRUD con especialidad)
  y recordatorios de vencimiento.
- **Dashboard admin**: socios nuevos del mes, socios sin rutina, rutinas terminadas
  por reasignar (con aviso en la campana), cumpleaños y próximas clases grupales.
- **Diccionario de ejercicios** ampliable (agregar/editar actividades).
- **Constructor de plantillas de rutinas** con N días configurables y semanas 1-4.
  Cada rutina se asigna a un socio desde su ficha, clonando la plantilla y
  precargando la semana 1.
- **Estados de rutina**: `asignada` -> `en_proceso` -> `completa`. El socio completa
  las semanas en `/usuario/mis-rutinas`; al terminar, el admin recibe el aviso para
  asignar una nueva.
- **Exportación PDF** en tres variantes:
  - copia del socio (con los datos cargados por el entrenador),
  - copia completa para administración,
  - planilla en blanco para completar a mano.
- **Actividades grupales** elegibles por el socio (informativas, sin reserva de turnos).
- **Reloj Tabata** para el socio (JavaScript puro, con beeps vía WebAudio).
- **Recordatorio de vencimiento** el día 10 de cada mes (tarea idempotente).

Fuera de alcance: control de ingreso, reconocimiento facial, llaveros y reserva de turnos/máquinas.

## Requisitos

- Python 3.10+
- PostgreSQL (o SQLite para desarrollo)
- Bibliotecas de sistema para WeasyPrint (Pango, Cairo, GDK-Pixbuf)

## Puesta en marcha

```bash
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
cp .env.example .env

./venv/bin/flask --app app.py db upgrade
./venv/bin/flask --app app.py seed
./venv/bin/flask --app app.py run --debug
```

Credenciales de administrador de seed: `admin@corpo.gym` / `admin1234`.

### Correo

El envío de credenciales usa `smtplib`. Configurá `MAIL_SERVER`, `MAIL_PORT`,
`MAIL_USE_TLS`/`MAIL_USE_SSL`, `MAIL_USERNAME`, `MAIL_PASSWORD` y
`MAIL_DEFAULT_SENDER` en `.env`. En desarrollo, si `MAIL_SERVER` está vacío, el
correo se registra en el log y la contraseña temporal se muestra por pantalla.

## Calidad

```bash
./venv/bin/ruff check .
./venv/bin/python -m pytest -q
```

## Modelo de datos

El modelo entidad-relación para pgModeler está en `inits/modelo-gimnasio.dbm`.

## Estructura

Ver `AGENTS.md`.
