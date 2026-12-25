import csv
import hashlib
import secrets

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import auditoria, documentos, listas, normas, prazos, regras
from .acesso import conferir_segundo_fator, papel
from .forms import (
    DiligenciaForm, DocumentoForm, ImportacaoForm, IncidenteForm, OperacaoForm, RespostaDiligenciaForm, SistemaForm, TokenForm, UsuarioForm,
    VinculoSuapForm,
)
from .minutas import CATALOGO, POR_CHAVE, disponiveis, preencher
from .models import (
    Andamento, ConferenciaNorma, Diligencia, Documento, Incidente, Operacao, RegistroAuditoria, Sistema, Solicitacao, TokenAPI, Unidade, Usuario,
    VersaoOperacao,
)
from .servicos import avisar, avisar_titular
from .views_publico import resposta_pdf

P = Usuario.Papel


def _impedido(request, impedimentos):
    for i in impedimentos:
        messages.error(request, i)


# --- Painel ---------------------------------------------------------------------------------------

@papel(*P.values)
def painel(request):
    u, hoje = request.user, timezone.localdate()
    c = {}
    if u.encarregado:
        abertas = Solicitacao.objects.exclude(status=Solicitacao.Status.CONCLUIDA)
        c = {
            "solicitacoes": abertas[:20], "n_abertas": abertas.count(), "n_vencidas": abertas.filter(prazo__lt=hoje).count(),
            "operacoes": Operacao.objects.filter(status=Operacao.Status.EM_ANALISE),
            "incidentes": Incidente.objects.filter(encerrado_em=None),
            "rascunhos": Documento.objects.filter(status=Documento.Status.RASCUNHO)[:20],
            "diligencias_atrasadas": Diligencia.objects.filter(respondida_em=None, prazo__lt=hoje).select_related("unidade", "solicitacao"),
            "normas_vencidas": [n for n in _normas() if n["vencida"]],
        }
    elif u.ponto_focal:
        minhas = Diligencia.objects.filter(unidade=u.unidade_id or -1).select_related("solicitacao")
        c = {"diligencias": minhas.filter(respondida_em=None).exclude(solicitacao__status=Solicitacao.Status.CONCLUIDA).order_by("prazo"),
             "respondidas": minhas.exclude(respondida_em=None).order_by("-respondida_em")[:20], "hoje": hoje}
    elif u.papel == P.SERVIDOR:
        c = {
            "operacoes": _operacoes_visiveis(u).exclude(status=Operacao.Status.HOMOLOGADA),
        }
    return render(request, "lgpd/painel.html", c)


# --- Solicitações de titulares ----------------------------------------------------------------------

@papel(P.ENCARREGADO)
def solicitacoes(request):
    qs = Solicitacao.objects.all()
    if request.GET.get("situacao") != "todas":
        qs = qs.exclude(status=Solicitacao.Status.CONCLUIDA)
    if q := request.GET.get("protocolo", "").strip():
        qs = qs.filter(protocolo__icontains=q)
    return render(request, "lgpd/solicitacoes.html", {"pagina": Paginator(qs, 30).get_page(request.GET.get("p"))})


@papel(P.ENCARREGADO)
def solicitacao(request, pk):
    s = get_object_or_404(Solicitacao, pk=pk)
    auditoria.registrar("solicitacao.vista", request=request, objeto=f"solicitação {s.protocolo}")
    return render(request, "lgpd/solicitacao.html", {
        "s": s, "metodos": Solicitacao.Metodo.choices, "resultados": Solicitacao.Resultado.choices,
        "form_diligencia": DiligenciaForm(solicitacao=s), "modelos": disponiveis("solicitacao", s),
        "prazo_legal": prazos.explicacao(s.direito), "admite_prorrogacao": prazos.admite_prorrogacao(s.direito), "cpf": request.session.pop("cpf_revelado", None),
    })


def _aberta(pk):
    """Deve ser chamada dentro de transação."""
    s = get_object_or_404(Solicitacao.objects.select_for_update(), pk=pk)
    if not s.aberta:
        raise PermissionDenied("Solicitação concluída não admite alteração.")
    return s


@require_POST
@papel(P.ENCARREGADO)
def revelar_cpf(request, pk):
    s = get_object_or_404(Solicitacao, pk=pk)
    motivo = request.POST.get("motivo", "").strip()
    if len(motivo) < 10:
        messages.error(request, "Informe o motivo da consulta ao CPF completo (mínimo de 10 caracteres).")
    else:
        auditoria.registrar("cpf.revelado", request=request, objeto=f"solicitação {s.protocolo}", detalhe=f"motivo: {motivo}")
        request.session["cpf_revelado"] = s.cpf
    return redirect("solicitacao", pk)


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def conferir_identidade(request, pk):
    s = _aberta(pk)
    metodo = request.POST.get("metodo")
    if metodo not in Solicitacao.Metodo.values:
        messages.error(request, "Escolha o meio de conferência.")
    elif s.identidade_em:
        messages.error(request, "A identidade já foi conferida.")
    else:
        s.identidade_metodo, s.identidade_em, s.identidade_por = metodo, timezone.now(), request.user
        s.status = Solicitacao.Status.EM_ANALISE
        s.save()
        Andamento.objects.create(solicitacao=s, autor=request.user, texto="Identidade conferida. Pedido em análise.", publico=True)
        auditoria.registrar("identidade.conferida", request=request, objeto=f"solicitação {s.protocolo}", detalhe=f"meio={metodo}")
        avisar_titular(s)
    return redirect("solicitacao", pk)


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def abrir_diligencia(request, pk):
    s = _aberta(pk)
    form = DiligenciaForm(request.POST, solicitacao=s)
    if not s.identidade_em:
        messages.error(request, "Confira a identidade antes de acionar as unidades: dados não devem circular por pedido não confirmado.")
    elif form.is_valid():
        c = form.cleaned_data
        for unidade in c["unidades"]:
            Diligencia.objects.create(solicitacao=s, unidade=unidade, **{k: c[k] for k in ("providencia", "pergunta", "dados_busca", "prazo")})
            auditoria.registrar("diligencia.aberta", request=request, objeto=f"solicitação {s.protocolo}",
                                detalhe=f"unidade={unidade.sigla} prazo={c['prazo']} dados={','.join(c['dados_busca']) or 'nome'}")
            _avisar_ponto_focal(unidade, c["prazo"])
        messages.success(request, f"Demanda enviada a {len(c['unidades'])} unidade(s).")
    else:
        _impedido(request, [e for es in form.errors.values() for e in es])
    return redirect("solicitacao", pk)


def _avisar_ponto_focal(unidade, prazo):
    destinos = unidade.usuario_set.filter(is_active=True, papel=P.PONTO_FOCAL)
    if not destinos.exists():
        # Sem ponto focal a demanda ficaria parada sem ninguém saber.
        destinos = [settings.INSTITUICAO["encarregado_email"]]
        assunto, texto = f"Unidade {unidade.sigla} sem ponto focal", "Há demanda enviada a unidade sem ponto focal ativo. Peça o cadastro ou registre a resposta recebida por outro meio."
    else:
        destinos = [e for e in destinos.values_list("email", flat=True) if e]
        assunto, texto = "Demanda do encarregado aguarda resposta", f"Prazo: {prazo:%d/%m/%Y}. Acesse {settings.URL_PUBLICA}/painel/."
    transaction.on_commit(lambda: [avisar(e, assunto, texto) for e in destinos])


def _pistas(d):
    """O que a unidade pode ver do titular: o vínculo informado e só os dados liberados nesta demanda."""
    s = d.solicitacao
    itens = [(rotulo, getattr(s, n)) for n, rotulo in (("campus", "Campus ou unidade"), ("atividade", "O que fez na instituição"), ("curso_setor", "Curso, evento ou setor"),
                                                       ("periodo", "Período"), ("onde_achar", "Onde acredita que estão"))]
    itens += [(rotulo, getattr(s, n)) for n, (rotulo, _) in listas.DADOS_BUSCA.items() if n in d.dados_busca]
    return [(r, v) for r, v in itens if v]


@papel(P.PONTO_FOCAL, P.ENCARREGADO)
def responder_diligencia(request, pk):
    with transaction.atomic():
        d = get_object_or_404(Diligencia.objects.select_for_update(), pk=pk)
        if not request.user.encarregado and d.unidade_id != request.user.unidade_id:
            auditoria.registrar("acesso.negado", request=request, objeto=request.path)
            negado = True
        else:
            negado = False
            if d.respondida_em or not d.solicitacao.aberta:
                messages.error(request, "Esta diligência já foi respondida ou a solicitação foi concluída.")
                return redirect("painel")
            form = RespostaDiligenciaForm(request.POST or None, diligencia=d)
            if request.method == "POST" and form.is_valid():
                form.gravar(request.user)
                auditoria.registrar("diligencia.respondida", request=request, objeto=f"solicitação {d.solicitacao.protocolo}",
                                    detalhe=f"unidade={d.unidade.sigla} localizou={d.localizou}")
                messages.success(request, "Resposta registrada.")
                return redirect("painel")
            if request.method == "GET":
                auditoria.registrar("diligencia.vista", request=request, objeto=f"solicitação {d.solicitacao.protocolo}")
    if negado:
        raise PermissionDenied
    return render(request, "lgpd/diligencia.html", {"d": d, "s": d.solicitacao, "form": form, "pistas": _pistas(d)})


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def devolver_diligencia(request, pk):
    d = get_object_or_404(Diligencia.objects.select_for_update(of=("self",)), pk=pk)
    motivo = request.POST.get("motivo", "").strip()[:2000]
    if not d.respondida_em or not d.solicitacao.aberta:
        raise PermissionDenied
    if not motivo:
        messages.error(request, "Diga o que a unidade precisa completar.")
    else:
        d.devolucao, d.respondida_em, d.respondida_por = motivo, None, None
        d.save()
        auditoria.registrar("diligencia.devolvida", request=request, objeto=f"solicitação {d.solicitacao.protocolo}", detalhe=f"unidade={d.unidade.sigla}")
        _avisar_ponto_focal(d.unidade, d.prazo)
    return redirect("solicitacao", d.solicitacao_id)


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def anotar(request, pk):
    s = _aberta(pk)
    if texto := request.POST.get("texto", "").strip()[:5000]:
        publico = request.POST.get("publico") == "on"
        Andamento.objects.create(solicitacao=s, autor=request.user, texto=texto, publico=publico)
        auditoria.registrar("andamento.incluido", request=request, objeto=f"solicitação {s.protocolo}", detalhe=f"visível ao titular={publico}")
        if publico:
            avisar_titular(s)
    return redirect("solicitacao", pk)


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def concluir(request, pk):
    s = _aberta(pk)
    resultado = request.POST.get("resultado")
    impedimentos = regras.travas_conclusao(s, resultado) if resultado in Solicitacao.Resultado.values else ["Escolha o resultado."]
    if impedimentos:
        _impedido(request, impedimentos)
    else:
        s.status, s.resultado, s.concluida_em = Solicitacao.Status.CONCLUIDA, resultado, timezone.now()
        s.save()
        Andamento.objects.create(solicitacao=s, autor=request.user, publico=True,
                                 texto=f"Solicitação concluída: {s.get_resultado_display()}. A resposta está disponível nesta página.")
        auditoria.registrar("solicitacao.concluida", request=request, objeto=f"solicitação {s.protocolo}",
                            detalhe=f"resultado={resultado} no_prazo={timezone.localdate() <= s.prazo}")
        avisar_titular(s)
        messages.success(request, "Solicitação concluída.")
    return redirect("solicitacao", pk)


# --- Inventário -------------------------------------------------------------------------------------

def _operacoes_visiveis(u):
    qs = Operacao.objects.select_related("unidade")
    return qs if u.encarregado or u.auditor else qs.filter(unidade=u.unidade_id or -1)


@papel(P.SERVIDOR, P.ENCARREGADO, P.AUDITOR)
def inventario(request):
    qs = _operacoes_visiveis(request.user)
    if q := request.GET.get("q", "").strip():
        qs = qs.filter(Q(nome__icontains=q) | Q(finalidade__icontains=q) | Q(unidade__sigla__icontains=q))
    return render(request, "lgpd/inventario.html", {"pagina": Paginator(qs, 30).get_page(request.GET.get("p"))})


def _retrato(o):
    r = {f.name: getattr(o, f.name) for f in o._meta.fields
         if f.name not in ("id", "codigo", "status", "unidade", "criado_por", "criado_em", "atualizado_em", "devolucao")}
    return r | {"unidade": str(o.unidade)}


@papel(P.SERVIDOR, P.ENCARREGADO)
@transaction.atomic
def editar_operacao(request, pk=None):
    o = get_object_or_404(_operacoes_visiveis(request.user), pk=pk) if pk else None
    if o and o.status == Operacao.Status.EM_ANALISE and not request.user.encarregado:
        messages.error(request, "A operação está em análise do encarregado.")
        return redirect("operacao", o.pk)
    form = OperacaoForm(request.POST or None, instance=o, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        nova = form.save(commit=False)
        if not o:
            nova.criado_por = request.user
        if form.has_changed() and nova.status == Operacao.Status.HOMOLOGADA:
            # A versão homologada continua publicada até a nova homologação.
            nova.status = Operacao.Status.RASCUNHO
        nova.save()
        auditoria.registrar("operacao.salva", request=request, objeto=f"operação {nova.codigo}", detalhe=f"campos={','.join(form.changed_data)}")
        return redirect("operacao", nova.pk)
    return render(request, "lgpd/operacao_form.html", {"form": form, "o": o})


@papel(P.SERVIDOR, P.ENCARREGADO, P.AUDITOR)
def operacao(request, pk):
    o = get_object_or_404(_operacoes_visiveis(request.user), pk=pk)
    campos = [(f.verbose_name, _exibir(o, f.name)) for f in o._meta.fields
              if f.name not in ("id", "codigo", "status", "criado_por", "devolucao", "criado_em", "atualizado_em", "nome")]
    return render(request, "lgpd/operacao.html", {
        "o": o, "campos": campos, "travas": regras.travas_operacao(o), "modelos": disponiveis("operacao"),
    })


def _exibir(o, nome):
    v = getattr(o, nome)
    tabelas = {"base_art7": regras.ART7, "base_art11": regras.ART11, "hipotese_art26": regras.ART26,
               "hipotese_art33": regras.ART33, "destinacao": regras.DESTINACAO}
    if nome in tabelas:
        return tabelas[nome].get(v, "")
    if isinstance(v, bool):
        return "Sim" if v else "Não"
    return ", ".join(v) if isinstance(v, list) else v


@require_POST
@papel(P.SERVIDOR, P.ENCARREGADO)
@transaction.atomic
def tramitar_operacao(request, pk):
    o = get_object_or_404(_operacoes_visiveis(request.user).select_for_update(of=("self",)), pk=pk)
    acao, S = request.POST.get("acao"), Operacao.Status
    if acao == "enviar" and o.status == S.RASCUNHO:
        o.status, o.devolucao = S.EM_ANALISE, ""
    elif acao == "devolver" and request.user.encarregado and o.status == S.EM_ANALISE:
        o.devolucao = request.POST.get("motivo", "").strip()
        if not o.devolucao:
            messages.error(request, "Informe o que a unidade deve ajustar.")
            return redirect("operacao", pk)
        o.status = S.RASCUNHO
    elif acao == "homologar" and request.user.encarregado and o.status != S.HOMOLOGADA:
        if impedimentos := regras.travas_operacao(o):
            _impedido(request, impedimentos)
            return redirect("operacao", pk)
        o.status, o.devolucao = S.HOMOLOGADA, ""
        ultima = o.ultima_versao
        VersaoOperacao.objects.create(operacao=o, numero=ultima.numero + 1 if ultima else 1, retrato=_retrato(o), homologada_por=request.user)
    else:
        raise PermissionDenied
    o.save()
    auditoria.registrar(f"operacao.{acao}", request=request, objeto=f"operação {o.codigo}")
    return redirect("operacao", pk)


# --- Incidentes ---------------------------------------------------------------------------------------

@papel(P.ENCARREGADO)
def incidentes(request):
    return render(request, "lgpd/incidentes.html", {"itens": Incidente.objects.all()})


@papel(P.ENCARREGADO)
@transaction.atomic
def editar_incidente(request, pk=None):
    i = get_object_or_404(Incidente.objects.select_for_update(), pk=pk) if pk else None
    if i and i.encerrado_em:
        messages.error(request, "Incidente encerrado não admite alteração.")
        return redirect("incidente", pk)
    form = IncidenteForm(request.POST or None, instance=i)
    if request.method == "POST" and form.is_valid():
        n = form.save(commit=False)
        if not i:
            n.criado_por = request.user
        n.save()
        auditoria.registrar("incidente.salvo", request=request, objeto=f"incidente {n.pk}", detalhe=f"campos={','.join(form.changed_data)}")
        return redirect("incidente", n.pk)
    return render(request, "lgpd/incidente_form.html", {"form": form, "i": i})


@papel(P.ENCARREGADO)
def incidente(request, pk):
    i = get_object_or_404(Incidente, pk=pk)
    auditoria.registrar("incidente.visto", request=request, objeto=f"incidente {i.pk}")
    ordem = ["tipo", "ocorrido_em", "ciencia_em", "descricao", "natureza_dados", "titulares", "total_titulares", "operador", "afeta_direitos", "criterios",
             "medidas_previas", "medidas_adotadas", "riscos", "justificativa_risco", "motivo_demora", "comunicado_anpd_em",
             "protocolo_anpd", "comunicado_titulares_em", "meio_titulares", "comunicacao_publica", "declaracao_anpd_em", "complemento_anpd_em"]
    campos = [(i._meta.get_field(c).verbose_name, i.get_tipo_display() if c == "tipo" else _exibir(i, c)) for c in ordem]
    return render(request, "lgpd/incidente.html", {
        "i": i, "campos": campos, "travas": regras.travas_incidente(i), "modelos": disponiveis("incidente"),
        "prazo": prazos.prazo_incidente(i.ciencia_em), "relogios": prazos.relogios_incidente(i) if i.risco_relevante is not False else [],
        "hoje": timezone.localdate(),
    })


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def encerrar_incidente(request, pk):
    i = get_object_or_404(Incidente.objects.select_for_update(), pk=pk, encerrado_em=None)
    if impedimentos := regras.travas_incidente(i):
        _impedido(request, impedimentos)
    else:
        i.encerrado_em = timezone.now()
        i.save()
        auditoria.registrar("incidente.encerrado", request=request, objeto=f"incidente {i.pk}", detalhe=f"risco_relevante={i.risco_relevante}")
    return redirect("incidente", pk)


# --- Documentos -----------------------------------------------------------------------------------------

@papel(P.ENCARREGADO)
def catalogo(request):
    docs = Paginator(Documento.objects.select_related("solicitacao", "operacao", "incidente"), 30).get_page(request.GET.get("p"))
    return render(request, "lgpd/catalogo.html", {"catalogo": CATALOGO, "pagina": docs})


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def novo_documento(request):
    m = POR_CHAVE.get(request.POST.get("modelo"))
    if not m:
        raise PermissionDenied
    doc = Documento(modelo=m.chave, titulo=m.titulo, autor=request.user)
    if m.contexto != "avulso":
        pk = request.POST.get("alvo", "")
        if not pk.isdigit():
            raise PermissionDenied
        if m.contexto == "solicitacao":
            doc.solicitacao = _aberta(pk)
            if m not in disponiveis("solicitacao", doc.solicitacao):
                raise PermissionDenied
        elif m.contexto == "operacao":
            doc.operacao = get_object_or_404(Operacao, pk=pk)
        else:
            doc.incidente = get_object_or_404(Incidente, pk=pk, encerrado_em=None)
    doc.dados = preencher(doc)
    doc.save()
    auditoria.registrar("documento.criado", request=request, objeto=f"documento {doc.codigo}", detalhe=f"modelo={m.chave}")
    return redirect("documento", doc.codigo)


@papel(P.ENCARREGADO)
def documento(request, codigo):
    with transaction.atomic():
        doc = get_object_or_404(Documento.objects.select_for_update(of=("self",)), codigo=codigo)
        m, rascunho = POR_CHAVE[doc.modelo], doc.status == Documento.Status.RASCUNHO
        form = DocumentoForm(request.POST or None, modelo=m, initial=doc.dados) if rascunho else None
        if request.method == "POST":
            if not rascunho:
                messages.error(request, "Documento assinado não pode ser alterado. Torne-o sem efeito e emita outro.")
                return redirect("documento", codigo)
            if form.is_valid():
                doc.dados = form.dados()
                doc.save()
                auditoria.registrar("documento.salvo", request=request, objeto=f"documento {doc.codigo}")
                messages.success(request, "Rascunho salvo.")
                return redirect("documento", codigo)
    auditoria.registrar("documento.visto", request=request, objeto=f"documento {doc.codigo}")
    return render(request, "lgpd/documento.html", {
        "doc": doc, "modelo": m, "form": form, "previa": documentos.montar(doc) if rascunho else doc.conteudo,
        "travas": documentos.travas(doc) if rascunho else [], "integro": rascunho or documentos.integro(doc),
        "form_suap": VinculoSuapForm(), "voltar": _pagina_do_alvo(doc),
    })


def _pagina_do_alvo(doc):
    for nome in ("solicitacao", "operacao", "incidente"):
        if pk := getattr(doc, f"{nome}_id"):
            return nome, pk
    return None


@papel(P.ENCARREGADO)
def documento_pdf(request, codigo):
    doc = get_object_or_404(Documento, codigo=codigo)
    auditoria.registrar("documento.baixado", request=request, objeto=f"documento {doc.codigo}")
    if doc.status == Documento.Status.RASCUNHO:
        return resposta_pdf(documentos.gerar_pdf(doc, documentos.montar(doc)), f"RASCUNHO-{doc.codigo}")
    return resposta_pdf(doc.pdf_externo or doc.pdf, doc.codigo)


@require_POST
@papel(P.ENCARREGADO)
def assinar_documento(request, codigo):
    doc = get_object_or_404(Documento, codigo=codigo)
    if request.POST.get("ciencia") != "on":
        messages.error(request, "Confirme que leu o documento.")
    elif not conferir_segundo_fator(request.user, request.POST.get("codigo_2f")):
        auditoria.registrar("assinatura.recusada", request=request, objeto=f"documento {doc.codigo}")
        messages.error(request, "O código do segundo fator não confere. Cada código serve uma só vez: aguarde o próximo.")
    else:
        try:
            doc = documentos.assinar(doc.pk, request)
        except documentos.TravaError as e:
            _impedido(request, e.impedimentos)
        else:
            if doc.solicitacao:
                avisar_titular(doc.solicitacao)
            messages.success(request, "Documento assinado.")
    return redirect("documento", codigo)


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def descartar_documento(request, codigo):
    doc = get_object_or_404(Documento.objects.select_for_update(of=("self",)), codigo=codigo)
    if doc.status == Documento.Status.RASCUNHO:
        destino = _pagina_do_alvo(doc)
        doc.delete()
        auditoria.registrar("documento.descartado", request=request, objeto=f"documento {codigo}")
        return redirect(*destino) if destino else redirect("catalogo")
    motivo = request.POST.get("motivo", "").strip()
    if doc.status != Documento.Status.ASSINADO or not motivo:
        messages.error(request, "Informe o motivo para tornar o documento sem efeito.")
    elif doc.solicitacao and not doc.solicitacao.aberta:
        messages.error(request, "A solicitação já foi concluída com base neste documento.")
    elif doc.modelo == "prorrogacao":
        messages.error(request, "A prorrogação já foi comunicada ao titular e alterou o prazo.")
    else:
        doc.status, doc.motivo_sem_efeito = Documento.Status.SEM_EFEITO, motivo
        doc.save()
        auditoria.registrar("documento.sem_efeito", request=request, objeto=f"documento {codigo}")
    return redirect("documento", codigo)


@require_POST
@papel(P.ENCARREGADO)
@transaction.atomic
def vincular_suap(request, codigo):
    doc = get_object_or_404(Documento.objects.select_for_update(of=("self",)), codigo=codigo, status=Documento.Status.ASSINADO)
    form = VinculoSuapForm(request.POST, request.FILES)
    if doc.suap_numero:
        messages.error(request, "O documento já está vinculado ao SUAP.")
    elif form.is_valid():
        d = form.cleaned_data
        doc.suap_numero, doc.suap_verificador = d["suap_numero"], d["suap_verificador"]
        if d["arquivo"]:
            doc.pdf_externo, doc.hash_pdf_externo = d["arquivo"], hashlib.sha256(d["arquivo"]).hexdigest()
        doc.save()
        auditoria.registrar("documento.vinculado_suap", request=request, objeto=f"documento {doc.codigo}",
                            detalhe=f"suap={doc.suap_numero} sha256={doc.hash_pdf_externo}")
        messages.success(request, "Documento do SUAP vinculado.")
    else:
        _impedido(request, [e for es in form.errors.values() for e in es])
    return redirect("documento", codigo)


# --- Auditoria --------------------------------------------------------------------------------------------

def _trilha(request):
    qs = RegistroAuditoria.objects.all()
    if q := request.GET.get("q", "").strip():
        qs = qs.filter(Q(objeto__icontains=q) | Q(ator__icontains=q) | Q(acao__icontains=q))
    return qs


@papel(P.AUDITOR, P.ENCARREGADO)
def trilha(request):
    resultado = None
    if "verificar" in request.GET:
        integra, total, mensagem = auditoria.verificar()
        resultado = {"integra": integra, "total": total, "mensagem": mensagem}
        auditoria.registrar("trilha.verificada", request=request, detalhe=f"íntegra={integra} registros={total}")
    return render(request, "lgpd/trilha.html", {"pagina": Paginator(_trilha(request), 50).get_page(request.GET.get("p")), "resultado": resultado})


def _celula(v):
    """Impede que planilha execute como fórmula um texto da trilha."""
    v = str(v)
    return "'" + v if v[:1] in "=+-@\t\r" else v


@papel(P.AUDITOR, P.ENCARREGADO)
def exportar_trilha(request):
    auditoria.registrar("trilha.exportada", request=request)
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = 'attachment; filename="trilha-auditoria.csv"'
    r.write("\ufeff")
    w = csv.writer(r, delimiter=";")
    w.writerow(["id", "quando", "ator", "ip", "ação", "objeto", "detalhe", "elo anterior", "elo"])
    for t in _trilha(request).order_by("id").iterator():
        w.writerow([_celula(x) for x in (t.pk, t.quando.isoformat(), t.ator, t.ip, t.acao, t.objeto, t.detalhe, t.anterior, t.elo)])
    return r


# --- Administração técnica ----------------------------------------------------------------------------------

@papel(P.ADMIN)
def usuarios(request):
    return render(request, "lgpd/usuarios.html", {"usuarios": Usuario.objects.select_related("unidade").order_by("nome"), "unidades": Unidade.objects.all(), "login_local": settings.LOGIN_LOCAL})


def _senha_provisoria(u):
    senha = secrets.token_urlsafe(12)
    u.set_password(senha)
    u.trocar_senha = True
    return senha


@require_POST
@papel(P.ADMIN)
def nova_senha(request, pk):
    """Quem esqueceu a senha recebe outra provisória. A troca derruba as sessões abertas da conta."""
    u = get_object_or_404(Usuario, pk=pk)
    if not settings.LOGIN_LOCAL or u.pk == request.user.pk:
        raise PermissionDenied
    senha = _senha_provisoria(u)
    u.falhas, u.bloqueado_ate = 0, None
    u.save()
    auditoria.registrar("senha.provisoria", request=request, objeto=f"usuário {u.username}")
    if u.email:
        avisar(u.email, "Senha provisória criada", "O administrador criou uma senha provisória para a sua conta na plataforma LGPD. Se não pediu, avise-o.")
    messages.success(request, f"Senha provisória de {u}, mostrada só agora: {senha}")
    return redirect("usuarios")


@papel(P.ADMIN)
@transaction.atomic
def editar_usuario(request, pk=None):
    u = get_object_or_404(Usuario, pk=pk) if pk else None
    form = UsuarioForm(request.POST or None, instance=u)
    if request.method == "POST" and form.is_valid():
        senha = None
        novo = form.save(commit=False)
        if u and u.pk == request.user.pk and (novo.papel != P.ADMIN or not novo.is_active):
            messages.error(request, "Você não pode retirar o seu próprio acesso.")
            return redirect("usuarios")
        if not u:
            if settings.LOGIN_LOCAL:
                senha = _senha_provisoria(novo)
            else:
                novo.set_unusable_password()
        novo.save()
        auditoria.registrar("usuario.salvo", request=request, objeto=f"usuário {novo.username}", detalhe=f"papel={novo.papel} ativo={novo.is_active}")
        if novo.papel == P.ENCARREGADO and ("papel" in form.changed_data or not u):
            transaction.on_commit(lambda: avisar(
                settings.INSTITUICAO["encarregado_email"], "Papel de encarregado atribuído na plataforma LGPD",
                f"O administrador técnico atribuiu o papel de encarregado à matrícula {novo.username}. Se não reconhece, apure."))
        if senha:
            messages.success(request, f"Conta criada. Senha provisória, mostrada só agora: {senha} A pessoa criará a própria senha no primeiro acesso.")
        return redirect("usuarios")
    return render(request, "lgpd/formulario.html", {"form": form, "titulo": "Usuário", "voltar": "usuarios"})


@require_POST
@papel(P.ADMIN)
def reiniciar_segundo_fator(request, pk):
    u = get_object_or_404(Usuario, pk=pk)
    u.totp_segredo, u.totp_confirmado = "", False
    u.save()
    auditoria.registrar("segundo_fator.reiniciado", request=request, objeto=f"usuário {u.username}")
    if u.email:
        avisar(u.email, "Segundo fator reiniciado", "O seu segundo fator na plataforma LGPD foi reiniciado. Se não pediu, avise o administrador técnico.")
    messages.success(request, "Segundo fator reiniciado.")
    return redirect("usuarios")


@require_POST
@papel(P.ADMIN)
def nova_unidade(request):
    sigla, nome = request.POST.get("sigla", "").strip()[:30], request.POST.get("nome", "").strip()[:200]
    if not sigla or not nome:
        messages.error(request, "Informe sigla e nome.")
    elif Unidade.objects.filter(sigla=sigla).exists():
        messages.error(request, "Já existe unidade com essa sigla.")
    else:
        Unidade.objects.create(sigla=sigla, nome=nome, campus=request.POST.get("campus") == "on")
        auditoria.registrar("unidade.criada", request=request, objeto=sigla)
    return redirect("usuarios")


@papel(P.ADMIN, P.ENCARREGADO)
def sistemas(request):
    return render(request, "lgpd/sistemas.html", {"sistemas": Sistema.objects.prefetch_related("unidades")})


@papel(P.ADMIN, P.ENCARREGADO)
def editar_sistema(request, pk=None):
    form = SistemaForm(request.POST or None, instance=get_object_or_404(Sistema, pk=pk) if pk else None)
    if request.method == "POST" and form.is_valid():
        s = form.save()
        auditoria.registrar("sistema.salvo", request=request, objeto=s.nome, detalhe=f"em uso={s.ativo}")
        return redirect("sistemas")
    return render(request, "lgpd/formulario.html", {"form": form, "titulo": "Sistema ou arquivo", "voltar": "sistemas"})


@papel(P.ADMIN)
@transaction.atomic
def importar(request):
    form = ImportacaoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        novos = 0
        for tipo, nome, texto in form.cleaned_data["linhas"]:
            if tipo in ("CAMPUS", "UNIDADE"):
                _, criado = Unidade.objects.update_or_create(sigla=nome, defaults={"nome": texto, "campus": tipo == "CAMPUS"})
            else:
                _, criado = Sistema.objects.update_or_create(nome=nome, defaults={"descricao": texto, "tipo": tipo})
            novos += criado
        total = len(form.cleaned_data["linhas"])
        auditoria.registrar("lista.importada", request=request, detalhe=f"itens={total} novos={novos}")
        messages.success(request, f"{novos} incluído(s) e {total - novos} atualizado(s).")
        return redirect("sistemas")
    return render(request, "lgpd/importar.html", {"form": form})


# --- Normas aplicadas ----------------------------------------------------------------------------------------

def _normas():
    ultimas, hoje = {}, timezone.localdate()
    for c in ConferenciaNorma.objects.select_related("por"):
        ultimas.setdefault(c.norma, c)
    linhas = []
    for n in normas.NORMAS:
        c = ultimas.get(n.chave)
        quando = c.quando if c else n.conferida_em
        linhas.append({"n": n, "quando": quando, "conferencia": c, "vencida": (hoje - quando).days > normas.VALIDADE_DIAS})
    return linhas


@papel(P.ENCARREGADO, P.AUDITOR, P.ADMIN)
def normas_aplicadas(request):
    if request.method == "POST":
        chave, resultado = request.POST.get("norma"), request.POST.get("resultado", "").strip()[:2000]
        if not request.user.encarregado or chave not in normas.POR_CHAVE:
            raise PermissionDenied
        if len(resultado) < 10:
            messages.error(request, "Descreva o que foi conferido e se houve mudança.")
        else:
            ConferenciaNorma.objects.create(norma=chave, resultado=resultado, por=request.user)
            auditoria.registrar("norma.conferida", request=request, objeto=normas.POR_CHAVE[chave].nome)
        return redirect("normas")
    return render(request, "lgpd/normas.html", {"linhas": _normas(), "validade": normas.VALIDADE_DIAS})


@papel(P.ADMIN)
def tokens(request):
    form, valor = TokenForm(request.POST or None), None
    if request.method == "POST" and form.is_valid():
        t = form.save(commit=False)
        valor = "lgpd_" + secrets.token_urlsafe(32)
        t.resumo, t.escopos = hashlib.sha256(valor.encode()).hexdigest(), form.cleaned_data["escopos"]
        t.save()
        auditoria.registrar("token.criado", request=request, objeto=t.nome, detalhe=",".join(t.escopos))
        form = TokenForm()
    return render(request, "lgpd/tokens.html", {"form": form, "tokens": TokenAPI.objects.all(), "valor": valor})


@require_POST
@papel(P.ADMIN)
def revogar_token(request, pk):
    t = get_object_or_404(TokenAPI, pk=pk)
    t.ativo = False
    t.save()
    auditoria.registrar("token.revogado", request=request, objeto=t.nome)
    return redirect("tokens")
