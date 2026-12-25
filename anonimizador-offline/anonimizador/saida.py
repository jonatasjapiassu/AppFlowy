"""Gera arquivos novos a partir só do texto limpo. O original nunca é copiado, então não sobram metadados nem trechos ocultos."""
import io
from datetime import datetime
from xml.sax.saxutils import escape


def docx(texto):
    from docx import Document

    d = Document()
    d.core_properties.author = d.core_properties.comments = ""
    d.core_properties.created = d.core_properties.modified = datetime(2000, 1, 1)
    for linha in texto.split("\n"):
        d.add_paragraph(linha)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def pdf(texto):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    estilo = ParagraphStyle("p", fontName="Times-Roman", fontSize=12, leading=17, spaceAfter=6)
    b = io.BytesIO()
    SimpleDocTemplate(b, pagesize=A4, leftMargin=3 * cm, rightMargin=2 * cm, topMargin=2.5 * cm, bottomMargin=2 * cm, invariant=1).build(
        [Paragraph(escape(l), estilo) if l.strip() else Spacer(1, 8) for l in texto.split("\n")])
    return b.getvalue()


def txt(texto):
    return texto.encode("utf-8")


FORMATOS = {"docx": docx, "pdf": pdf, "txt": txt}
