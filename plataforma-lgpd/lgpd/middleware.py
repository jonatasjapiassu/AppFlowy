from django.conf import settings
from django.shortcuts import redirect

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


class SegurancaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = CSP
        if settings.SUAP["url"]:
            # O navegador aplica form-action também ao redirecionamento para o login do SUAP.
            self.csp = CSP.replace("form-action 'self'", f"form-action 'self' {settings.SUAP['url']}")

    def __call__(self, request):
        ip = request.META.get("REMOTE_ADDR", "")
        if settings.PROXY_CONFIAVEL:
            # Só o último valor foi escrito pelo proxy; os anteriores podem ter sido forjados pelo cliente.
            ip = request.META.get("HTTP_X_FORWARDED_FOR", ip).split(",")[-1].strip()
        request.ip = ip
        resposta = self.get_response(request)
        resposta["Content-Security-Policy"] = self.csp
        resposta["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.path.startswith(settings.STATIC_URL):
            resposta["Cache-Control"] = "no-store"
        return resposta


class SegundoFatorMiddleware:
    """Usuário autenticado sem o segundo fator nesta sessão só alcança as telas de segundo fator e de saída."""

    LIVRES = {"/segundo-fator/", "/sair/"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.user.is_authenticated
            and not request.session.get("segundo_fator")
            and request.path not in self.LIVRES
            and not request.path.startswith(settings.STATIC_URL)
        ):
            return redirect("segundo_fator")
        if (
            request.user.is_authenticated
            and request.user.trocar_senha
            and request.path not in self.LIVRES | {"/senha/"}
            and not request.path.startswith(settings.STATIC_URL)
        ):
            return redirect("trocar_senha")
        return self.get_response(request)
