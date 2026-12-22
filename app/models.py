import json
from datetime import date, datetime, timedelta

from flask_login import UserMixin
from sqlalchemy import event
from sqlalchemy.orm.attributes import get_history
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


@login_manager.user_loader
def load_user(user_id):
    return Usuario.query.get(int(user_id))


class Rol(db.Model):
    __tablename__ = 'roles'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False, unique=True)
    descripcion = db.Column(db.String(255))

    usuarios = db.relationship('Usuario', back_populates='rol', lazy=True)

    def __repr__(self):
        return f'<Rol {self.nombre}>'


class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuarios'

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), nullable=False, unique=True)
    username = db.Column(db.String(100), unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    debe_cambiar_password = db.Column(db.Boolean, default=False, nullable=False)
    id_rol = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'))

    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    fecha_actualizacion = db.Column(db.DateTime, onupdate=datetime.utcnow)

    rol = db.relationship('Rol', back_populates='usuarios')
    miembro = db.relationship('Miembro', back_populates='usuario', uselist=False)

    rutinas_creadas = db.relationship('Rutina', back_populates='creador')
    secciones = db.relationship('UsuarioSeccion', back_populates='usuario',
                                cascade='all, delete-orphan')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.rol and self.rol.nombre == 'admin'

    def is_entrenador(self):
        return self.rol and self.rol.nombre == 'entrenador'

    def is_staff(self):
        return self.is_admin() or self.is_entrenador()

    def is_user(self):
        return self.rol and self.rol.nombre in ('usuario', 'member', 'user')

    def puede_ver_finanzas(self):
        return self.puede_acceder('pagos')

    def es_principal(self):
        """True si es el admin principal definido en ADMIN_PRINCIPAL (.env)."""
        from flask import current_app
        principal = (current_app.config.get('ADMIN_PRINCIPAL') or '').strip().lower()
        return bool(principal) and bool(self.email) and self.email.strip().lower() == principal

    def permiso_seccion(self, seccion):
        """True/False si hay fila explícita; None si decide el rol."""
        for fila in self.secciones:
            if fila.seccion == seccion:
                return fila.permitido
        return None

    def default_seccion(self, seccion):
        """Permiso por defecto de la sección según el rol."""
        if seccion == 'usuarios':
            return self.es_principal()
        if self.is_admin():
            return True
        if self.is_entrenador():
            return seccion not in ('pagos', 'analitica')
        return False

    def puede_acceder(self, seccion):
        """¿Puede acceder a una sección del backoffice?

        'usuarios' siempre lo decide ADMIN_PRINCIPAL (no se puede sobreescribir);
        el admin principal tiene acceso total; después manda la fila explícita
        y, si no hay, el default del rol.
        """
        if seccion == 'usuarios':
            return self.es_principal()
        if self.es_principal():
            return True
        explicito = self.permiso_seccion(seccion)
        if explicito is not None:
            return explicito
        return self.default_seccion(seccion)

    def nombre_visible(self):
        """Nombre para mostrar en UI: no expone el correo."""
        if self.miembro:
            return self.miembro.nombre_mostrar or self.miembro.nombre_completo()
        return self.username or self.email

    def __repr__(self):
        return f'<Usuario {self.email}>'


class UsuarioSeccion(db.Model):
    """Permiso explícito de un usuario staff sobre una sección del backoffice.

    Solo se guardan las filas que difieren del default del rol (admin: todo,
    entrenador: todo salvo finanzas).
    """
    __tablename__ = 'usuario_secciones'

    id = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    seccion = db.Column(db.String(40), nullable=False)
    permitido = db.Column(db.Boolean, default=True, nullable=False)

    usuario = db.relationship('Usuario', back_populates='secciones')

    __table_args__ = (db.UniqueConstraint('id_usuario', 'seccion', name='uq_usuario_seccion'),)

    def __repr__(self):
        return f'<UsuarioSeccion {self.id_usuario}:{self.seccion}={self.permitido}>'


class Plan(db.Model):
    __tablename__ = 'planes'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    tipo_plan = db.Column(db.String(20), nullable=False)  # 2_dias,3_dias,completo,familiar
    dias_rutina = db.Column(db.Integer, nullable=False)
    permite_mezclar = db.Column(db.Boolean, default=False, nullable=False)
    orientacion = db.Column(db.String(20), nullable=False)  # rutina,grupal,mixto
    precio = db.Column(db.Numeric(10, 2), nullable=False)
    duracion_dias = db.Column(db.Integer, nullable=False)
    # Descuento que aplica a la cuota de una familia que usa este plan (p. ej. Familiar: 3000)
    descuento_familiar = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    descripcion = db.Column(db.Text)
    activo = db.Column(db.Boolean, default=True, nullable=False)

    miembros = db.relationship('Miembro', back_populates='plan')

    def es_familiar(self):
        return self.tipo_plan == 'familiar'

    def __repr__(self):
        return f'<Plan {self.nombre}>'


class Miembro(db.Model):
    __tablename__ = 'socix'

    id = db.Column(db.Integer, primary_key=True)
    dni = db.Column(db.String(20), unique=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    nombre_mostrar = db.Column(db.String(200))  # nombre visible en UI (no expone correo)
    telefono = db.Column(db.String(50))
    email = db.Column(db.String(150))
    fecha_nacimiento = db.Column(db.Date)
    direccion = db.Column(db.String(255))
    estado = db.Column(db.String(20), default='activo')
    id_plan = db.Column(db.Integer, db.ForeignKey('planes.id'))
    fecha_inicio = db.Column(db.Date)
    fecha_vencimiento = db.Column(db.Date)
    fecha_inicio_membresia = db.Column(db.Date)
    fecha_vencimiento_membresia = db.Column(db.Date)
    estado_membresia = db.Column(db.String(20), default='activa', nullable=False)
    tiene_actividades_grupales = db.Column(db.Boolean, default=False, nullable=False)
    plan_orientacion_elegida = db.Column(db.String(20))  # rutina/grupal
    bloqueado_para_rutina = db.Column(db.Boolean, default=False, nullable=False)
    notas = db.Column(db.Text)

    # Familia / responsable de pago
    id_familia = db.Column(db.Integer, db.ForeignKey('familias.id'))
    es_responsable_pago = db.Column(db.Boolean, default=False, nullable=False)

    # Ficha médica
    apto_fisico = db.Column(db.Boolean, default=False, nullable=False)
    fecha_apto_fisico = db.Column(db.Date)
    observaciones_medicas = db.Column(db.Text)
    contacto_emergencia_nombre = db.Column(db.String(150))
    contacto_emergencia_telefono = db.Column(db.String(50))
    ficha_medica_completa = db.Column(db.Boolean, default=False, nullable=False)
    fecha_ficha_medica = db.Column(db.DateTime)

    plan = db.relationship('Plan', back_populates='miembros')
    usuario = db.relationship('Usuario', back_populates='miembro', uselist=False)
    pagos = db.relationship('Pago', back_populates='miembro', cascade='all, delete-orphan')
    rutinas = db.relationship('Rutina', back_populates='miembro')
    actividades_inscriptas = db.relationship('MiembroActividadGrupal', back_populates='miembro', cascade='all, delete-orphan')
    recordatorios = db.relationship('RecordatorioVencimiento', back_populates='miembro', cascade='all, delete-orphan')
    condiciones = db.relationship('SocixCondicionMedica', back_populates='miembro', cascade='all, delete-orphan')
    alergias = db.relationship('SocixAlergia', back_populates='miembro', cascade='all, delete-orphan')
    medicamentos = db.relationship('SocixMedicamento', back_populates='miembro', cascade='all, delete-orphan')
    historial_rutinas = db.relationship('SocixRutinaHistorial', back_populates='miembro', cascade='all, delete-orphan')
    familia = db.relationship('Familia', back_populates='miembros',
                              foreign_keys='Miembro.id_familia')

    def nombre_completo(self):
        return f"{self.nombre} {self.apellido}".strip()

    def es_de_familia(self):
        return self.id_familia is not None

    def extender_membresia(self, dias, desde=None):
        """Extiende la membresía en `dias` días desde `desde` (hoy por defecto), o
        desde el vencimiento actual si aún no venció. Devuelve la nueva fecha."""
        base = desde or date.today()
        if self.fecha_vencimiento_membresia and self.fecha_vencimiento_membresia > base:
            base = self.fecha_vencimiento_membresia
        nueva = base + timedelta(days=dias)
        self.fecha_vencimiento_membresia = nueva
        if not self.fecha_inicio_membresia:
            self.fecha_inicio_membresia = base
        self.estado_membresia = 'activa'
        return nueva

    def revertir_membresia(self, dias, hasta):
        """Resta `dias` al vencimiento si coincide con `hasta` (extensión a revertir)."""
        if self.fecha_vencimiento_membresia == hasta:
            nueva = hasta - timedelta(days=dias)
            self.fecha_vencimiento_membresia = nueva
            if self.fecha_inicio_membresia and self.fecha_inicio_membresia > nueva:
                self.fecha_inicio_membresia = None
            if nueva < date.today():
                self.estado_membresia = 'vencida'
            return nueva
        return self.fecha_vencimiento_membresia

    def edad(self):
        if not self.fecha_nacimiento:
            return None
        hoy = datetime.utcnow().date()
        return hoy.year - self.fecha_nacimiento.year - (
            (hoy.month, hoy.day) < (self.fecha_nacimiento.month, self.fecha_nacimiento.day))

    def cumple_hoy(self):
        if not self.fecha_nacimiento:
            return False
        hoy = datetime.utcnow().date()
        return (hoy.month, hoy.day) == (self.fecha_nacimiento.month, self.fecha_nacimiento.day)

    def rutina_activa(self):
        return next((r for r in self.rutinas if r.activa and not r.es_template), None)

    def condiciones_activas(self):
        return [c for c in self.condiciones if c.activa]

    # -------- Orientación del plan (rutina vs. actividades grupales) --------
    def es_mixto(self):
        return bool(self.plan and self.plan.permite_mezclar)

    def es_responsable_familiar(self):
        """True si es el responsable de pago de una familia (plan familiar)."""
        return bool(self.plan and self.plan.es_familiar())

    def puede_rutina(self):
        if self.es_responsable_familiar():
            return False
        return not self.bloqueado_para_rutina

    def puede_inscribirse_actividades(self):
        """Planes sin mezcla: solo si el socio eligió 'grupal'.

        El responsable de pago familiar no entrena: no puede inscribirse.
        """
        if self.es_responsable_familiar():
            return False
        if self.es_mixto():
            return True
        return self.plan_orientacion_elegida == 'grupal'

    def aplicar_regla_exclusion(self):
        """Sincroniza elección/bloqueo según el plan y las inscripciones activas."""
        plan = self.plan
        if not plan:
            return
        if plan.permite_mezclar:
            self.plan_orientacion_elegida = 'mixto'
            self.bloqueado_para_rutina = False
            return
        if self.tiene_actividades_grupales or self.plan_orientacion_elegida == 'grupal':
            self.plan_orientacion_elegida = 'grupal'
            self.bloqueado_para_rutina = True
        else:
            self.plan_orientacion_elegida = 'rutina'
            self.bloqueado_para_rutina = False

    def orientacion_descripcion(self):
        if self.es_mixto():
            return 'mixto'
        return self.plan_orientacion_elegida or 'rutina'

    def elegir_orientacion(self, opcion):
        """El socio elige a qué aplica su plan: 'rutina' o 'grupal' (excluyente).

        Los planes 'completo' (mezcla) no eligen: tienen ambas cosas.
        """
        if self.es_mixto():
            self.plan_orientacion_elegida = 'mixto'
            self.bloqueado_para_rutina = False
            return 'mixto'
        if opcion not in ('rutina', 'grupal'):
            return None
        self.plan_orientacion_elegida = opcion
        if opcion == 'rutina':
            for inscripcion in self.actividades_inscriptas:
                if inscripcion.activa:
                    inscripcion.activa = False
            self.tiene_actividades_grupales = False
            self.bloqueado_para_rutina = False
        else:
            self.bloqueado_para_rutina = True
        return opcion

    def proxima_clave_rutina(self):
        """Clave (mes, número) de la próxima rutina: mes siguiente al de la anterior
        (o el actual si no hay) y número 1 para la primera, n+1 para las siguientes."""
        hoy = date.today()
        anteriores = [r for r in self.rutinas if not r.es_template and r.mes is not None]
        if anteriores:
            ultima = max(anteriores, key=lambda r: (r.mes, r.numero or 0))
            mes = ultima.mes + 1 if ultima.mes < 12 else 1
            numero = (ultima.numero or 0) + 1
        else:
            mes, numero = hoy.month, 1
        return mes, numero

    def __repr__(self):
        return f'<Miembro {self.nombre_completo()}>'


class Familia(db.Model):
    """Grupo familiar: el plan familiar requiere al menos 3 socios;
    uno de ellos (el designado) es el responsable de pago."""
    __tablename__ = 'familias'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    id_responsable = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    id_plan_familiar = db.Column(db.Integer, db.ForeignKey('planes.id'), nullable=False)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    responsable = db.relationship('Miembro', foreign_keys=[id_responsable])
    plan_familiar = db.relationship('Plan')
    miembros = db.relationship('Miembro', back_populates='familia',
                               foreign_keys='Miembro.id_familia')

    def miembros_cobrables(self):
        """Miembros que pagan cuota (con plan asignado y activos), incluye al responsable."""
        return [m for m in self.miembros
                if m.estado == 'activo' and m.plan and not m.plan.es_familiar()]

    def __repr__(self):
        return f'<Familia {self.nombre}>'


class Pago(db.Model):
    __tablename__ = 'pagos'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    monto = db.Column(db.Numeric(10, 2), nullable=False)
    fecha_pago = db.Column(db.Date, nullable=False)
    concepto = db.Column(db.String(255))
    comprobante = db.Column(db.String(255))
    estado = db.Column(db.String(20), default='aprobado', nullable=False)
    observaciones = db.Column(db.Text)

    # Nuevos campos para pasarela / efectivo / finanzas
    metodo = db.Column(db.String(20), default='efectivo', nullable=False)
    # efectivo | transferencia | mercadopago | tarjeta | otro
    periodo = db.Column(db.String(7))  # 'YYYY-MM' – mes de cuota que cubre
    id_preferencia_mp = db.Column(db.String(64))
    id_pago_mp = db.Column(db.String(64), unique=True)
    estado_mp = db.Column(db.String(30))  # estado crudo de MP: approved, pending, etc.
    fecha_vencimiento_hasta = db.Column(db.Date)  # hasta cuándo extendió la membresía
    id_usuario_registro = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    creado_en = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    actualizado_en = db.Column(db.DateTime, onupdate=datetime.utcnow)

    miembro = db.relationship('Miembro', back_populates='pagos')
    usuario_registro = db.relationship('Usuario', foreign_keys=[id_usuario_registro])
    detalles = db.relationship('PagoDetalle', back_populates='pago', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Pago {self.id} - {self.monto}>'


class PagoDetalle(db.Model):
    """Una línea por cada socio cubierto por un pago (para el plan familiar
    un solo cobro genera varias líneas, una por miembro)."""
    __tablename__ = 'pagos_detalles'

    id = db.Column(db.Integer, primary_key=True)
    id_pago = db.Column(db.Integer, db.ForeignKey('pagos.id'), nullable=False)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    monto = db.Column(db.Numeric(10, 2), nullable=False)
    periodo = db.Column(db.String(7), nullable=False)
    id_plan = db.Column(db.Integer, db.ForeignKey('planes.id'))
    recargo_mora = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    descuento_familiar = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    vencimiento_generado = db.Column(db.Date)

    pago = db.relationship('Pago', back_populates='detalles')
    miembro = db.relationship('Miembro')
    plan = db.relationship('Plan')

    def __repr__(self):
        return f'<PagoDetalle socio={self.id_socix} monto={self.monto}>'


class Ejercicio(db.Model):
    __tablename__ = 'ejercicios'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    grupo_muscular = db.Column(db.String(100))
    categoria = db.Column(db.String(100))
    descripcion = db.Column(db.Text)
    instrucciones = db.Column(db.Text)
    imagen_url = db.Column(db.String(255))
    video_url = db.Column(db.String(255))
    activo = db.Column(db.Boolean, default=True, nullable=False)
    es_precalentamiento = db.Column(db.Boolean, default=False, nullable=False)

    rutina_ejercicios = db.relationship('RutinaEjercicio', back_populates='ejercicio')

    def __repr__(self):
        return f'<Ejercicio {self.nombre}>'


class Semana(db.Model):
    __tablename__ = 'semanas'

    id = db.Column(db.Integer, primary_key=True)
    peso = db.Column(db.Numeric(6, 2))
    series = db.Column(db.Integer)
    repeticiones = db.Column(db.String(50))
    completada = db.Column(db.Boolean, default=False, nullable=False)

    def __repr__(self):
        return f'<Semana {self.id}>'


class Rutina(db.Model):
    __tablename__ = 'rutinas'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'))
    nombre = db.Column(db.String(150))
    mes = db.Column(db.Integer)
    numero = db.Column(db.Integer)
    dias_totales = db.Column(db.Integer, nullable=False)
    tipo = db.Column(db.String(40), default='rutina_principal', nullable=False)
    objetivo = db.Column(db.Text)
    observaciones = db.Column(db.Text)
    id_usuario_creador = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    activa = db.Column(db.Boolean, default=True, nullable=False)
    es_template = db.Column(db.Boolean, default=False, nullable=False)
    permitir_exportar_pdf = db.Column(db.Boolean, default=True, nullable=False)
    estado = db.Column(db.String(20), default='asignada', nullable=False)
    fecha_completada = db.Column(db.DateTime)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    fecha_actualizacion = db.Column(db.DateTime, onupdate=datetime.utcnow)

    miembro = db.relationship('Miembro', back_populates='rutinas')
    creador = db.relationship('Usuario', back_populates='rutinas_creadas')
    dias = db.relationship('RutinaDia', back_populates='rutina', cascade='all, delete-orphan', order_by='RutinaDia.numero_dia')
    ejercicios = db.relationship('RutinaEjercicio', back_populates='rutina',
                                 cascade='all, delete', foreign_keys='RutinaEjercicio.id_rutina')

    ESTADOS = ('asignada', 'en_proceso', 'completa')

    __table_args__ = (db.UniqueConstraint('id_socix', 'mes', 'numero', name='uq_rutina_socix_mes_numero'),)

    @property
    def etiqueta(self):
        if self.nombre:
            return self.nombre
        if self.mes is not None:
            return f'{self.mes:02d}/{self.numero or 1}'
        return f'Rutina #{self.id or "nueva"}'

    @property
    def precalentamientos(self):
        return sorted((e for e in self.ejercicios if e.es_precalentamiento and e.id_rutina_dia is None),
                      key=lambda e: e.orden)

    @property
    def sostenes(self):
        return sorted((e for e in self.ejercicios if e.es_sosten and e.id_rutina_dia is None),
                      key=lambda e: e.orden)

    def semanas_completadas(self):
        """Solo cuentan las semanas de los ejercicios por día (4 por ejercicio).
        Los valores iniciales no marcan la semana como hecha: hay que tildarla."""
        total = 0
        hechas = 0
        for re in self.ejercicios:
            if re.id_rutina_dia is None:
                continue
            for sem in re.lista_semanas():
                total += 1
                if sem and sem.completada:
                    hechas += 1
        return hechas, total

    def progreso(self):
        hechas, total = self.semanas_completadas()
        return round(hechas * 100 / total) if total else 0

    def recalcular_estado(self):
        hechas, total = self.semanas_completadas()
        if total and hechas >= total:
            self.estado = 'completa'
            if not self.fecha_completada:
                self.fecha_completada = datetime.utcnow()
            self._registrar_historial()
        elif hechas > 0:
            self.estado = 'en_proceso'
            self.fecha_completada = None
        else:
            self.estado = 'asignada'
            self.fecha_completada = None
        return self.estado

    def _registrar_historial(self):
        if not self.id_socix:
            return
        existente = SocixRutinaHistorial.query.filter_by(id_socix=self.id_socix, id_rutina=self.id).first()
        if not existente:
            db.session.add(SocixRutinaHistorial(id_socix=self.id_socix, id_rutina=self.id))

    def __repr__(self):
        return f'<Rutina {self.nombre}>'


class RutinaDia(db.Model):
    __tablename__ = 'rutina_dias'

    id = db.Column(db.Integer, primary_key=True)
    id_rutina = db.Column(db.Integer, db.ForeignKey('rutinas.id'), nullable=False)
    numero_dia = db.Column(db.Integer, nullable=False)
    nombre_dia = db.Column(db.String(100))
    orden = db.Column(db.Integer, default=1, nullable=False)

    rutina = db.relationship('Rutina', back_populates='dias')
    ejercicios = db.relationship('RutinaEjercicio', back_populates='dia', cascade='all, delete-orphan', order_by='RutinaEjercicio.orden')

    __table_args__ = (db.UniqueConstraint('id_rutina', 'numero_dia', name='uq_rutina_dias_rutina_numero'),)

    def __repr__(self):
        return f'<RutinaDia D{self.numero_dia}>'


class RutinaEjercicio(db.Model):
    __tablename__ = 'rutina_ejercicios'

    id = db.Column(db.Integer, primary_key=True)
    id_rutina = db.Column(db.Integer, db.ForeignKey('rutinas.id'), nullable=False)
    id_rutina_dia = db.Column(db.Integer, db.ForeignKey('rutina_dias.id'))
    id_ejercicio = db.Column(db.Integer, db.ForeignKey('ejercicios.id'), nullable=False)
    orden = db.Column(db.Integer, default=1, nullable=False)
    descanso = db.Column(db.String(50))
    es_precalentamiento = db.Column(db.Boolean, default=False, nullable=False)
    es_sosten = db.Column(db.Boolean, default=False, nullable=False)
    notas = db.Column(db.Text)

    id_semana_1 = db.Column(db.Integer, db.ForeignKey('semanas.id'))
    id_semana_2 = db.Column(db.Integer, db.ForeignKey('semanas.id'))
    id_semana_3 = db.Column(db.Integer, db.ForeignKey('semanas.id'))
    id_semana_4 = db.Column(db.Integer, db.ForeignKey('semanas.id'))

    rutina = db.relationship('Rutina', back_populates='ejercicios', foreign_keys=[id_rutina])
    dia = db.relationship('RutinaDia', back_populates='ejercicios')
    ejercicio = db.relationship('Ejercicio', back_populates='rutina_ejercicios')

    semana_1 = db.relationship('Semana', foreign_keys=[id_semana_1], cascade='all, delete-orphan', single_parent=True)
    semana_2 = db.relationship('Semana', foreign_keys=[id_semana_2], cascade='all, delete-orphan', single_parent=True)
    semana_3 = db.relationship('Semana', foreign_keys=[id_semana_3], cascade='all, delete-orphan', single_parent=True)
    semana_4 = db.relationship('Semana', foreign_keys=[id_semana_4], cascade='all, delete-orphan', single_parent=True)

    def lista_semanas(self):
        return [self.semana_1, self.semana_2, self.semana_3, self.semana_4]

    def __repr__(self):
        return f'<RutinaEjercicio {self.id}>'


class ActividadGrupal(db.Model):
    __tablename__ = 'actividades_grupales'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    disciplina = db.Column(db.String(100))
    descripcion = db.Column(db.Text)
    imagen_url = db.Column(db.String(255))
    activa = db.Column(db.Boolean, default=True, nullable=False)
    cupos = db.Column(db.Integer)
    id_entrenador = db.Column(db.Integer, db.ForeignKey('entrenadores.id'))
    horarios_info = db.Column(db.Text)
    observaciones = db.Column(db.Text)

    entrenador = db.relationship('Entrenador', back_populates='actividades')
    inscripciones = db.relationship('MiembroActividadGrupal', back_populates='actividad', cascade='all, delete-orphan')
    horarios = db.relationship('Horario', back_populates='actividad', cascade='all, delete-orphan',
                               order_by='Horario.orden')

    def horarios_resumen(self):
        grupos = {}
        for h in sorted(self.horarios, key=lambda x: x.orden):
            grupos.setdefault(h.dia_semana, []).append(
                f'{h.hora_inicio.strftime("%H:%M")}-{h.hora_fin.strftime("%H:%M")}')
        return '; '.join(f'{dia}: {", ".join(items)}' for dia, items in grupos.items())

    def __repr__(self):
        return f'<ActividadGrupal {self.nombre}>'


class MiembroActividadGrupal(db.Model):
    __tablename__ = 'socix_actividades_grupales'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    id_actividad_grupal = db.Column(db.Integer, db.ForeignKey('actividades_grupales.id'), nullable=False)
    fecha_inscripcion = db.Column(db.Date, default=datetime.utcnow().date, nullable=False)
    activa = db.Column(db.Boolean, default=True, nullable=False)
    observaciones = db.Column(db.Text)

    miembro = db.relationship('Miembro', back_populates='actividades_inscriptas')
    actividad = db.relationship('ActividadGrupal', back_populates='inscripciones')

    def __repr__(self):
        return f'<MiembroActividadGrupal {self.id}>'


class RecordatorioVencimiento(db.Model):
    __tablename__ = 'recordatorios_vencimiento'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    anio = db.Column(db.Integer, nullable=False)
    mes = db.Column(db.Integer, nullable=False)
    dia_notificado = db.Column(db.Integer)
    fecha_envio = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    canal = db.Column(db.String(50))
    enviado = db.Column(db.Boolean, default=True, nullable=False)

    miembro = db.relationship('Miembro', back_populates='recordatorios')

    __table_args__ = (db.UniqueConstraint('id_socix', 'anio', 'mes', name='uq_rec_venc_socix_anio_mes'),)

    def __repr__(self):
        return f'<RecordatorioVenc {self.id_socix} {self.anio}/{self.mes}>'


class Disciplina(db.Model):
    __tablename__ = 'disciplinas'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    imagen_url = db.Column(db.String(255))
    activa = db.Column(db.Boolean, default=True, nullable=False)

    def __repr__(self):
        return f'<Disciplina {self.nombre}>'


class Horario(db.Model):
    __tablename__ = 'horarios'

    id = db.Column(db.Integer, primary_key=True)
    id_actividad_grupal = db.Column(
        db.Integer, db.ForeignKey('actividades_grupales.id', ondelete='CASCADE'), nullable=False)
    dia_semana = db.Column(db.String(20), nullable=False)
    hora_inicio = db.Column(db.Time, nullable=False)
    hora_fin = db.Column(db.Time, nullable=False)
    orden = db.Column(db.Integer, default=0, nullable=False)
    profesor = db.Column(db.String(150))
    activa = db.Column(db.Boolean, default=True, nullable=False)

    actividad = db.relationship('ActividadGrupal', back_populates='horarios')

    def __repr__(self):
        return f'<Horario {self.dia_semana} {self.hora_inicio}>'


class Entrenador(db.Model):
    __tablename__ = 'entrenadores'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    dni = db.Column(db.String(20), unique=True)
    telefono = db.Column(db.String(50))
    email = db.Column(db.String(150))
    especialidad = db.Column(db.String(120))
    activo = db.Column(db.Boolean, default=True, nullable=False)
    notas = db.Column(db.Text)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    fecha_actualizacion = db.Column(db.DateTime, onupdate=datetime.utcnow)
    id_usuario = db.Column(db.Integer, db.ForeignKey('usuarios.id'))  # acceso al portal (rol entrenador)

    actividades = db.relationship('ActividadGrupal', back_populates='entrenador')
    usuario = db.relationship('Usuario', foreign_keys=[id_usuario], uselist=False)

    def nombre_completo(self):
        return f"{self.nombre} {self.apellido}".strip()

    def __repr__(self):
        return f'<Entrenador {self.nombre_completo()}>'


# ----------------------------- Ficha médica -----------------------------

class CondicionMedica(db.Model):
    __tablename__ = 'condiciones_medicas'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    categoria = db.Column(db.String(80))
    descripcion = db.Column(db.Text)
    contraindicaciones = db.Column(db.Text)
    activa = db.Column(db.Boolean, default=True, nullable=False)

    asignaciones = db.relationship('SocixCondicionMedica', back_populates='condicion')

    def __repr__(self):
        return f'<CondicionMedica {self.nombre}>'


class SocixCondicionMedica(db.Model):
    __tablename__ = 'socix_condiciones_medicas'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    id_condicion_medica = db.Column(db.Integer, db.ForeignKey('condiciones_medicas.id'), nullable=False)
    severidad = db.Column(db.String(20))  # leve, moderada, severa
    fecha_diagnostico = db.Column(db.Date)
    observaciones = db.Column(db.Text)
    activa = db.Column(db.Boolean, default=True, nullable=False)

    miembro = db.relationship('Miembro', back_populates='condiciones')
    condicion = db.relationship('CondicionMedica', back_populates='asignaciones')

    __table_args__ = (db.UniqueConstraint('id_socix', 'id_condicion_medica', name='uq_socix_condicion'),)

    def __repr__(self):
        return f'<SocixCondicionMedica {self.id_socix}/{self.id_condicion_medica}>'


class SocixAlergia(db.Model):
    __tablename__ = 'socix_alergias'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    tipo = db.Column(db.String(80))  # medicamento, alimento, ambiental
    descripcion = db.Column(db.Text, nullable=False)
    reaccion = db.Column(db.Text)
    activa = db.Column(db.Boolean, default=True, nullable=False)

    miembro = db.relationship('Miembro', back_populates='alergias')

    def __repr__(self):
        return f'<SocixAlergia {self.id}>'


class SocixMedicamento(db.Model):
    __tablename__ = 'socix_medicamentos'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    nombre = db.Column(db.String(150), nullable=False)
    dosis = db.Column(db.String(120))
    frecuencia = db.Column(db.String(120))
    motivo = db.Column(db.String(200))
    observaciones = db.Column(db.Text)
    activa = db.Column(db.Boolean, default=True, nullable=False)

    miembro = db.relationship('Miembro', back_populates='medicamentos')

    def __repr__(self):
        return f'<SocixMedicamento {self.id}>'


class SocixRutinaHistorial(db.Model):
    __tablename__ = 'socix_rutinas_historial'

    id = db.Column(db.Integer, primary_key=True)
    id_socix = db.Column(db.Integer, db.ForeignKey('socix.id'), nullable=False)
    id_rutina = db.Column(db.Integer, db.ForeignKey('rutinas.id'), nullable=False)
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    miembro = db.relationship('Miembro', back_populates='historial_rutinas')
    rutina = db.relationship('Rutina')

    __table_args__ = (db.UniqueConstraint('id_socix', 'id_rutina', name='uq_socix_rutina_historial'),)

    def __repr__(self):
        return f'<SocixRutinaHistorial {self.id_socix}/{self.id_rutina}>'


class Auditoria(db.Model):
    """Log de auditoría: cada acción sobre datos críticos queda registrada."""
    __tablename__ = 'auditoria'

    id = db.Column(db.Integer, primary_key=True)
    tabla = db.Column(db.String(60), nullable=False)
    accion = db.Column(db.String(10), nullable=False)  # insert / update / delete
    registro_id = db.Column(db.Integer)
    datos_anteriores = db.Column(db.Text)  # JSON con los valores previos
    datos_nuevos = db.Column(db.Text)      # JSON con los valores nuevos
    id_usuario = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    username = db.Column(db.String(100))   # snapshot del username al momento de la acción
    fecha = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    ip = db.Column(db.String(45))

    usuario = db.relationship('Usuario')

    def __repr__(self):
        return f'<Auditoria {self.tabla}.{self.accion} #{self.registro_id}>'


def generar_username(nombre, apellido):
    """Genera username tipo 'mfarah' / 'mlmodotti' a partir de nombre y apellido.

    Para nombres compuestos (María Laura) toma la inicial de cada palabra.
    Se eliminan acentos y caracteres no alfabéticos.
    """
    import unicodedata

    def _limpiar(texto):
        texto = unicodedata.normalize('NFKD', texto or '')
        return ''.join(c for c in texto if not unicodedata.combining(c))

    palabras = [p.strip() for p in _limpiar(nombre).split() if p.strip()]
    iniciales = ''.join(p[0].lower() for p in palabras) if palabras else 'x'
    ap = ''.join(c for c in _limpiar(apellido).lower() if c.isalpha())
    return f'{iniciales}{ap}'


# ---------------------------------------------------------------------------
# Auditoría automática vía eventos de SQLAlchemy
# ---------------------------------------------------------------------------


# Tablas que se auditan (agregar aquí las que correspondan)
TABLAS_AUDITADAS = {
    'socix', 'usuarios', 'planes', 'pagos', 'pagos_detalles', 'familias',
    'rutinas', 'actividades_grupales', 'horarios', 'entrenadores',
}

# Campos que nunca se loguean (contraseñas, etc.)
_CAMPOS_SENSIBLES = {'password_hash', 'debe_cambiar_password'}


def _serializar(objeto):
    """Serializa un modelo a dict plano para el log."""
    if objeto is None:
        return None
    datos = {}
    for col in objeto.__table__.columns:
        if col.name in _CAMPOS_SENSIBLES:
            continue
        valor = getattr(objeto, col.name)
        if hasattr(valor, 'isoformat'):
            valor = valor.isoformat()
        elif hasattr(valor, 'strftime'):
            valor = valor.strftime('%Y-%m-%d')
        datos[col.name] = str(valor) if valor is not None else None
    return datos


def _usuario_actual():
    """Obtiene el usuario actual (si hay request en curso)."""
    try:
        from flask import has_request_context
        if has_request_context():
            from flask_login import current_user
            if current_user.is_authenticated:
                return current_user._get_current_object()
    except Exception:
        pass
    return None


def _registrar_auditoria(tabla, accion, objeto, datos_anteriores=None):
    """Crea un registro de auditoría (no lanza excepciones)."""
    try:
        user = _usuario_actual()
        aud = Auditoria(
            tabla=tabla,
            accion=accion,
            registro_id=getattr(objeto, 'id', None),
            datos_anteriores=json.dumps(datos_anteriores, ensure_ascii=False, default=str) if datos_anteriores else None,
            datos_nuevos=json.dumps(_serializar(objeto), ensure_ascii=False, default=str) if accion != 'delete' else None,
            id_usuario=user.id if user else None,
            username=user.username if user else None,
        )
        try:
            from flask import has_request_context, request
            if has_request_context():
                aud.ip = request.remote_addr
        except Exception:
            pass
        db.session.add(aud)
        # No commit aquí: se hará junto con la transacción principal
    except Exception:
        pass  # la auditoría nunca debe romper la operación principal


def _auditar_insert(mapper, connection, target):
    if target.__tablename__ in TABLAS_AUDITADAS:
        _registrar_auditoria(target.__tablename__, 'insert', target)


def _auditar_update(mapper, connection, target):
    if target.__tablename__ not in TABLAS_AUDITADAS:
        return
    if not db.session.is_modified(target):
        return
    # Capturar valores anteriores del history de SQLAlchemy
    anteriores = {}
    for col in target.__table__.columns:
        if col.name in _CAMPOS_SENSIBLES:
            continue
        hist = get_history(target, col.name)
        if hist.deleted:
            anteriores[col.name] = str(hist.deleted[0])
    if anteriores:
        _registrar_auditoria(target.__tablename__, 'update', target, datos_anteriores=anteriores)


def _auditar_delete(mapper, connection, target):
    if target.__tablename__ in TABLAS_AUDITADAS:
        _registrar_auditoria(target.__tablename__, 'delete', target,
                             datos_anteriores=_serializar(target))


# Registrar listeners solo si no están ya (evita doble registro en reload)
for _modelo in (Miembro, Usuario, Plan, Pago, PagoDetalle, Familia):
    if not event.contains(_modelo, 'after_insert', _auditar_insert):
        event.listen(_modelo, 'after_insert', _auditar_insert)
    if not event.contains(_modelo, 'after_update', _auditar_update):
        event.listen(_modelo, 'after_update', _auditar_update)
    if not event.contains(_modelo, 'after_delete', _auditar_delete):
        event.listen(_modelo, 'after_delete', _auditar_delete)
