from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.views import PasswordChangeView
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from . import auditoria, suap, totp
from .acesso import bloqueado, conferir_segundo_fator, contar_falha, excedeu
from .models import Usuario

FALHA = "Usuário ou senha não confere, ou a conta está bloqueada por 15 minutos."


def _abrir_sessao(request, usuario, meio):
    login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
    request.session["segundo_fator"] = False
    auditoria.registrar("login", request=request, detalhe=f"meio={meio}")
    return redirect("segundo_fator")


def entrar(request):
    if request.method == "POST":
        if not settings.LOGIN_LOCAL:
            raise Http404
        nome = request.POST.get("usuario", "").strip()
        if excedeu("login", request.ip, 20, 900):
            messages.error(request, "Muitas tentativas. Aguarde 15 minutos.")
        else:
            conhecido = Usuario.objects.filter(username=nome).first()
            # authenticate() roda sempre, para que o tempo de resposta não revele se a conta existe.
            u = authenticate(request, username=nome, password=request.POST.get("senha", ""))
            if u and not bloqueado(u):
                return _abrir_sessao(request, u, "local")
            if conhecido and not u and not bloqueado(conhecido):
                contar_falha(conhecido.pk)
            auditoria.registrar("login.recusado", request=request, ator=conhecido.username if conhecido else "desconhecido")
            messages.error(request, FALHA)
    return render(request, "lgpd/entrar.html")


def _retorno(request):
    return settings.URL_PUBLICA + reverse("suap_retorno")


@require_POST
def suap_entrar(request):
    if not (settings.SUAP["url"] and settings.SUAP["client_id"]):
        raise Http404
    return redirect(suap.iniciar(request.session, _retorno(request)))


def suap_retorno(request):
    if not settings.SUAP["url"]:
        raise Http404
    try:
        if not request.GET.get("code"):
            raise suap.SuapError("O login no SUAP foi cancelado.")
        matricula = suap.concluir(request.session, request.GET["code"], request.GET.get("state", ""), _retorno(request))
    except suap.SuapError as e:
        auditoria.registrar("login.recusado", request=request, ator="suap", detalhe=str(e))
        messages.error(request, str(e))
        return redirect("entrar")
    u = Usuario.objects.filter(username=matricula, is_active=True).first()
    if not u or bloqueado(u):
        auditoria.registrar("login.recusado", request=request, ator="suap", detalhe="matrícula sem cadastro ativo ou bloqueada")
        messages.error(request, "Sua matrícula não tem acesso liberado a esta plataforma. Procure o administrador técnico.")
        return redirect("entrar")
    return _abrir_sessao(request, u, "suap")


def segundo_fator(request):
    if not request.user.is_authenticated:
        return redirect("entrar")
    u = request.user
    if not u.totp_segredo:
        u.totp_segredo = totp.novo_segredo()
        u.save(update_fields=["totp_segredo"])
    if request.method == "POST":
        if conferir_segundo_fator(u, request.POST.get("codigo"), exigir_confirmado=False):
            request.session.cycle_key()
            request.session["segundo_fator"] = True
            auditoria.registrar("segundo_fator.aceito", request=request)
            return redirect("painel")
        auditoria.registrar("segundo_fator.recusado", request=request)
        messages.error(request, "Código não confere. Após cinco erros a conta fica bloqueada por 15 minutos.")
    dados = {}
    if not u.totp_confirmado:
        dados = {"segredo": u.totp_segredo, "uri": totp.uri(u.totp_segredo, u.username, f"LGPD {settings.INSTITUICAO['sigla']}")}
    return render(request, "lgpd/segundo_fator.html", dados)


@require_POST
def sair(request):
    if request.user.is_authenticated:
        auditoria.registrar("logout", request=request)
    logout(request)
    return redirect("inicio")


class TrocarSenha(PasswordChangeView):
    template_name = "lgpd/trocar_senha.html"
    success_url = reverse_lazy("painel")

    def form_valid(self, form):
        r = super().form_valid(form)
        Usuario.objects.filter(pk=self.request.user.pk).update(trocar_senha=False)
        auditoria.registrar("senha.trocada", request=self.request)
        messages.success(self.request, "Senha trocada.")
        return r
