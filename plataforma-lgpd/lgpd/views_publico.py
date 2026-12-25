import hashlib
import secrets

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from . import auditoria, documentos, prazos, regras
from .acesso import excedeu
from .forms import AcompanharForm, SolicitacaoForm
from .models import Documento, Operacao, Solicitacao, resumo_codigo
from .servicos import registrar_solicitacao


def inicio(request):
    return render(request, "lgpd/inicio.html")


def nova_solicitacao(request):
    form = SolicitacaoForm(request.POST or None)
    if request.method == "POST":
        if excedeu("solicitacao", request.ip, 10, 3600):
            return render(request, "lgpd/aviso.html", {"titulo": "Muitas tentativas", "texto": "Aguarde uma hora ou procure o encarregado."}, status=429)
        if form.is_valid():
            s, codigo = registrar_solicitacao(form, request=request)
            # O comprovante só aparece nesta resposta; recarregar a página não o mostra de novo.
            return render(request, "lgpd/comprovante.html", {"s": s, "codigo": codigo, "prazo_legal": prazos.explicacao(s.direito)})
    return render(request, "lgpd/nova_solicitacao.html", {
        "form": form, "prazos_legais": [(r, prazos.explicacao(d)) for d, r in Solicitacao.Direito.choices]})


def _da_sessao(request):
    pk = request.session.get("titular")
    return Solicitacao.objects.filter(pk=pk, expurgada_em=None).first() if pk else None


def acompanhar(request):
    if request.method == "POST":
        if "sair" in request.POST:
            request.session.pop("titular", None)
            return redirect("acompanhar")
        form = AcompanharForm(request.POST)
        if form.is_valid():
            protocolo = form.cleaned_data["protocolo"].strip().upper()
            if excedeu("acompanhar-ip", request.ip, 20, 900) or excedeu("acompanhar-protocolo", protocolo, 10, 900):
                form.add_error(None, "Muitas tentativas. Aguarde 15 minutos.")
            else:
                s = Solicitacao.objects.filter(protocolo=protocolo, expurgada_em=None).first()
                esperado = s.codigo_hash if s else "0" * 64
                if secrets.compare_digest(esperado, resumo_codigo(form.cleaned_data["codigo"])):
                    request.session.cycle_key()
                    request.session["titular"] = s.pk
                    auditoria.registrar("titular.consulta", request=request, ator="titular", objeto=f"solicitação {s.protocolo}")
                    return redirect("acompanhar")
                form.add_error(None, "Protocolo ou código não confere.")
        return render(request, "lgpd/acompanhar.html", {"form": form})
    s = _da_sessao(request)
    if not s:
        return render(request, "lgpd/acompanhar.html", {"form": AcompanharForm()})
    return render(request, "lgpd/acompanhar_detalhe.html", {
        "s": s, "prazo_legal": prazos.explicacao(s.direito), "andamentos": s.andamentos.filter(publico=True), "documentos": s.documentos.filter(status=Documento.Status.ASSINADO),
    })


def pdf_titular(request, codigo):
    s = _da_sessao(request)
    if not s:
        return redirect("acompanhar")
    doc = get_object_or_404(Documento, codigo=codigo, solicitacao=s, status=Documento.Status.ASSINADO)
    auditoria.registrar("documento.baixado", request=request, ator="titular", objeto=f"documento {doc.codigo}")
    return resposta_pdf(doc.pdf_externo or doc.pdf, doc.codigo)


def resposta_pdf(conteudo, nome):
    r = HttpResponse(conteudo, content_type="application/pdf")
    r["Content-Disposition"] = f'attachment; filename="{nome}.pdf"'
    return r


def transparencia(request):
    versoes = [v for o in Operacao.objects.select_related("unidade").prefetch_related("versoes") if (v := o.ultima_versao)]
    return render(request, "lgpd/transparencia.html", {"versoes": versoes, "regras": regras})


def privacidade(request):
    return render(request, "lgpd/privacidade.html")


def validar(request):
    """Mostra só metadados: o teor do documento não é público."""
    doc = resultado = None
    codigo = (request.POST.get("codigo") or "").strip().upper()
    if request.method == "POST":
        if excedeu("validar", request.ip, 30, 900):
            messages.error(request, "Muitas tentativas. Aguarde 15 minutos.")
        else:
            doc = Documento.objects.filter(codigo=codigo).exclude(status=Documento.Status.RASCUNHO).first()
            if not doc:
                messages.error(request, "Não há documento assinado com esse código.")
            else:
                resultado = {"integro": documentos.integro(doc)}
                arq = request.FILES.get("arquivo")
                if arq:
                    h = hashlib.sha256()
                    for parte in arq.chunks():
                        h.update(parte)
                    resultado["arquivo"] = h.hexdigest() in (doc.hash_pdf, doc.hash_pdf_externo)
    return render(request, "lgpd/validar.html", {"doc": doc, "resultado": resultado, "codigo": codigo})
