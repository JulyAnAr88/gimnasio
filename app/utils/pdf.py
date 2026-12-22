from datetime import datetime
from io import BytesIO

from flask import render_template
from weasyprint import HTML


def _render_pdf(template_name, **context):
    context.setdefault('now', datetime.now())
    html = render_template(template_name, **context)
    pdf = HTML(string=html).write_pdf()
    return BytesIO(pdf)


def generar_pdf_usuario(rutina, miembro):
    return _render_pdf('routines/pdf_rutina.html', rutina=rutina, miembro=miembro, modo='usuario')


def generar_pdf_admin_completo(rutina, miembro):
    return _render_pdf('routines/pdf_rutina.html', rutina=rutina, miembro=miembro, modo='admin')


def generar_pdf_planilla_vacia(rutina=None, miembro=None, dias=None):
    return _render_pdf('routines/pdf_vacia.html', rutina=rutina, miembro=miembro, dias=dias or [])
