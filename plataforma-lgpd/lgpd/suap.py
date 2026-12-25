"""Login pelo SUAP (OAuth2, código de autorização).

A plataforma nunca recebe a senha do SUAP. O login só entra em conta que o administrador técnico
já cadastrou: o SUAP também autentica estudantes, e autenticar não é o mesmo que autorizar.
"""
import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings


class SuapError(Exception):
    pass


def iniciar(sessao, retorno):
    c = settings.SUAP
    estado = secrets.token_urlsafe(32)
    sessao["suap"] = {"estado": estado}
    params = {
        "response_type": "code", "client_id": c["client_id"], "redirect_uri": retorno,
        "scope": c["escopo"], "state": estado,
    }
    if c["pkce"]:
        verificador = secrets.token_urlsafe(64)
        sessao["suap"] = {"estado": estado, "verificador": verificador}
        resumo = hashlib.sha256(verificador.encode()).digest()
        params |= {"code_challenge": base64.urlsafe_b64encode(resumo).rstrip(b"=").decode(), "code_challenge_method": "S256"}
    return f"{c['url']}/o/authorize/?{urllib.parse.urlencode(params)}"


def _json(req):
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise SuapError("O SUAP não respondeu como esperado.") from e


def concluir(sessao, codigo, estado, retorno):
    """Troca o código pelo token e devolve a matrícula. O token é usado uma vez e descartado."""
    c, guardado = settings.SUAP, sessao.pop("suap", None)
    if not guardado or not estado or not secrets.compare_digest(guardado["estado"].encode(), estado.encode()):
        raise SuapError("Retorno de login inválido ou expirado. Tente de novo.")
    corpo = {
        "grant_type": "authorization_code", "code": codigo, "redirect_uri": retorno,
        "client_id": c["client_id"], "client_secret": c["client_secret"],
    }
    if "verificador" in guardado:
        corpo["code_verifier"] = guardado["verificador"]
    token = _json(urllib.request.Request(f"{c['url']}/o/token/", data=urllib.parse.urlencode(corpo).encode()))
    if not token.get("access_token"):
        raise SuapError("O SUAP não concedeu acesso.")
    eu = _json(urllib.request.Request(
        c["url"] + c["caminho_usuario"],
        headers={"Authorization": f"Bearer {token['access_token']}", "Accept": "application/json"},
    ))
    matricula = str(eu.get("identificacao") or eu.get("matricula") or "").strip()
    if not matricula:
        raise SuapError("O SUAP não informou a matrícula. Confira SUAP_ESCOPO e SUAP_CAMINHO_USUARIO.")
    return matricula
