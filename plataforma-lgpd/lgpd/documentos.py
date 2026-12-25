"""Montagem, travas, assinatura e PDF dos documentos."""
import hashlib
import io
import json
from datetime import date, datetime
from xml.sax.saxutils import escape

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from . import auditoria, prazos, regras
from .cifra import hmac_hex
from .minutas import POR_CHAVE
from .models import Documento, Solicitacao

PARTICULAS = {"da", "de", "do", "das", "dos", "e"}


class TravaError(Exception):
    def __init__(self, impedimentos):
        self.impedimentos = impedimentos
        super().__init__("; ".join(impedimentos))


def nome_proprio(nome):
    return " ".join(p if p in PARTICULAS else p[:1].upper() + p[1:] for p in nome.lower().split())


def _fmt(v):
    if isinstance(v, datetime):
        return timezone.localtime(v).strftime("%d/%m/%Y às %H:%M")
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v))
    return str(v or "").strip()


def objeto(doc):
    return doc.solicitacao or doc.operacao or doc.incidente


def bases_legais(o):
    partes = []
    if o.base_art7:
        partes.append(f"LGPD, art. 7º, {regras.ART7[o.base_art7]}")
    if o.base_art11:
        partes.append(f"LGPD, art. 11, {regras.ART11[o.base_art11]}")
    if o.previsao_legal:
        partes.append(o.previsao_legal)
    return "; ".join(partes)


def contexto(doc):
    i = settings.INSTITUICAO
    c = {"instituicao": i["nome"], "encarregado": i["encarregado"], "encarregado_email": i["encarregado_email"]}
    if s := doc.solicitacao:
        c |= {
            "protocolo": s.protocolo, "data_solicitacao": _fmt(timezone.localtime(s.criada_em).date()),
            "novo_prazo": _fmt(prazos.prazo_prorrogado(timezone.localtime(s.criada_em).date(), s.direito)),
        }
    if o := doc.operacao:
        c |= {
            "op_nome": o.nome, "op_gestor": o.gestor_responsavel or "autoridade não informada", "op_unidade": o.unidade.nome, "op_finalidade": o.finalidade or "não informada",
            "op_dados": "; ".join(filter(None, [o.dados_comuns, _fmt(o.dados_sensiveis)])) or "não informados",
            "op_bases": bases_legais(o) or "não informado",
            "op_compartilhamento": o.compartilhado_com or "não há uso compartilhado de dados.",
            "op_retencao": o.prazo_retencao or "não informada",
        }
    if n := doc.incidente:
        c |= {
            "inc_ciencia": _fmt(n.ciencia_em), "inc_ocorrido": _fmt(n.ocorrido_em) or "não foi possível determiná-la até o momento.",
            "inc_total": n.total_titulares, "inc_operador": n.operador, "inc_descricao": n.descricao, "inc_natureza": n.natureza_dados,
            "inc_titulares": n.titulares, "inc_previas": n.medidas_previas, "inc_adotadas": n.medidas_adotadas,
            "inc_riscos": n.riscos, "inc_demora": n.motivo_demora,
        }
    return c


def dados_visiveis(modelo, dados):
    """Descarta o que foi digitado em campo que a condição escondeu."""
    return {
        c.nome: dados.get(c.nome) for c in modelo.campos
        if not c.quando or dados.get(c.quando[0]) == c.quando[1]
    }


def montar(doc):
    m = POR_CHAVE[doc.modelo]
    dados = dados_visiveis(m, doc.dados)
    for c in m.campos:
        if c.tipo == "data" and dados.get(c.nome):
            dados[c.nome] = _fmt(date.fromisoformat(dados[c.nome]))
    valores = {k: _fmt(v) for k, v in dados.items()} | contexto(doc)
    paragrafos = []
    for item in m.paragrafos:
        condicao, texto = item if isinstance(item, tuple) else (None, item)
        if condicao is None or condicao(valores):
            # Os valores entram uma única vez: chaves digitadas pelo usuário não são interpretadas.
            paragrafo = texto.format_map(valores).rstrip()
            paragrafos.append(paragrafo if paragrafo.endswith((".", "!", "?", ":", ";", "”")) else paragrafo + ".")
    if m.desfecho:
        paragrafos.append(settings.INSTITUICAO["desfecho"])
    destinatario = []
    if m.destinatario == "titular":
        destinatario = [nome_proprio(doc.solicitacao.nome)]
    elif m.destinatario == "campo":
        destinatario = [nome_proprio(valores["destino"]), valores["cargo"]]
    return {"titulo": m.titulo.removeprefix("Resposta: ").capitalize() if m.chave.startswith("resposta_") else m.titulo,
            "destinatario": destinatario, "paragrafos": paragrafos}


def travas(doc):
    """Impedimentos à assinatura."""
    m, obj = POR_CHAVE[doc.modelo], objeto(doc)
    dados = dados_visiveis(m, doc.dados)
    e = [f"Preencha o campo “{c.rotulo}”." for c in m.campos if c.obrigatorio and c.nome in dados and not dados[c.nome]]
    if doc.status != Documento.Status.RASCUNHO:
        e.append("O documento não está mais em rascunho.")
    if s := doc.solicitacao:
        if not s.aberta:
            e.append("A solicitação já foi concluída.")
        if m.exige_identidade and not s.identidade_em:
            e.append("A identidade do titular ainda não foi conferida: nenhuma resposta sai antes disso.")
    if doc.incidente and doc.incidente.encerrado_em:
        e.append("O incidente já foi encerrado.")
    return e + m.travas(dados, obj)


def resumo(conteudo):
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _selo(doc):
    return hmac_hex("|".join([doc.codigo, doc.hash_conteudo, doc.hash_pdf, str(doc.assinado_por_id), doc.assinado_em.isoformat()]))


def integro(doc):
    return (
        doc.hash_conteudo == resumo(doc.conteudo)
        and doc.hash_pdf == hashlib.sha256(doc.pdf).hexdigest()
        and doc.selo == _selo(doc)
    )


@transaction.atomic
def assinar(doc_id, request):
    """O segundo fator é conferido por quem chama, imediatamente antes."""
    doc = Documento.objects.select_for_update().get(pk=doc_id)
    if doc.solicitacao_id:
        doc.solicitacao = Solicitacao.objects.select_for_update().get(pk=doc.solicitacao_id)
    if impedimentos := travas(doc):
        raise TravaError(impedimentos)
    doc.conteudo = montar(doc)
    doc.hash_conteudo = resumo(doc.conteudo)
    doc.assinado_por, doc.assinado_em = request.user, timezone.now()
    doc.status = Documento.Status.ASSINADO
    doc.pdf = gerar_pdf(doc, doc.conteudo)
    doc.hash_pdf = hashlib.sha256(doc.pdf).hexdigest()
    doc.selo = _selo(doc)
    doc.save()
    if doc.modelo == "prorrogacao":
        s = doc.solicitacao
        s.prazo = prazos.prazo_prorrogado(timezone.localtime(s.criada_em).date(), s.direito)
        s.prorrogada = True
        s.save()
    auditoria.registrar("documento.assinado", request=request, objeto=f"documento {doc.codigo}",
                        detalhe=f"modelo={doc.modelo} sha256_pdf={doc.hash_pdf}")
    return doc


def gerar_pdf(doc, conteudo):
    inst = settings.INSTITUICAO
    rascunho = doc.status == Documento.Status.RASCUNHO
    base = ParagraphStyle("base", fontName="Times-Roman", fontSize=12, leading=18, alignment=TA_JUSTIFY, spaceAfter=10)
    titulo = ParagraphStyle("titulo", parent=base, fontName="Times-Bold", alignment=TA_CENTER, spaceAfter=18)
    centro = ParagraphStyle("centro", parent=base, alignment=TA_CENTER, leading=15, spaceAfter=0)
    miudo = ParagraphStyle("miudo", parent=base, fontSize=9, leading=12)

    def p(texto, estilo=base):
        return Paragraph(escape(texto).replace("\n", "<br/>"), estilo)

    def moldura(canvas, d):
        canvas.saveState()
        canvas.setFont("Times-Bold", 11)
        canvas.drawCentredString(A4[0] / 2, A4[1] - 1.6 * cm, inst["nome"])
        canvas.setFont("Times-Roman", 9)
        canvas.drawCentredString(A4[0] / 2, A4[1] - 2.1 * cm, "Encarregado pelo Tratamento de Dados Pessoais")
        canvas.drawString(3 * cm, 1.3 * cm, f"Documento {doc.codigo}")
        canvas.drawRightString(A4[0] - 2 * cm, 1.3 * cm, f"Página {d.page}")
        if rascunho:
            canvas.setFont("Helvetica-Bold", 60)
            canvas.setFillGray(0.9)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "RASCUNHO")
        canvas.restoreState()

    corpo = [p(conteudo["titulo"].upper(), titulo)]
    if conteudo["destinatario"]:
        nome, *resto = conteudo["destinatario"]
        corpo.append(Paragraph("À pessoa titular" if doc.solicitacao_id else "A", ParagraphStyle("a", parent=base, spaceAfter=0)))
        corpo.append(Paragraph(f"<b>{escape(nome)}</b>", ParagraphStyle("b", parent=base, spaceAfter=0)))
        corpo += [p(r) for r in resto]
        corpo.append(Spacer(1, 10))
    corpo += [p(t) for t in conteudo["paragrafos"]]
    data = timezone.localtime(doc.assinado_em or timezone.now())
    fecho = [Spacer(1, 14), p(f"{inst['cidade']}, {data:%d/%m/%Y}.", centro), Spacer(1, 22)]
    if not rascunho:
        u = doc.assinado_por
        fecho += [
            Paragraph(f"<b>{escape(nome_proprio(str(u)))}</b>", centro),
            p(u.cargo or "Encarregado pelo Tratamento de Dados Pessoais", centro),
            Spacer(1, 16),
            p(f"Assinado eletronicamente por {u} em {data:%d/%m/%Y às %H:%M}, com senha ou login institucional e segundo fator. "
              f"Assinatura eletrônica simples (Lei nº 14.063/2020, art. 4º, I). Confira a autenticidade em "
              f"{settings.URL_PUBLICA}/validar/ com o código {doc.codigo}. "
              f"Resumo SHA-256 do conteúdo: {doc.hash_conteudo}.", miudo),
        ]
    corpo.append(KeepTogether(fecho))
    saida = io.BytesIO()
    SimpleDocTemplate(
        saida, pagesize=A4, leftMargin=3 * cm, rightMargin=2 * cm, topMargin=3 * cm, bottomMargin=2.2 * cm,
        title=conteudo["titulo"], author=inst["nome"], invariant=1,
    ).build(corpo, onFirstPage=moldura, onLaterPages=moldura)
    return saida.getvalue()
