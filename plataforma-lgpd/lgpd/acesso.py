"""Permissão por papel, limite de tentativas e conferência do segundo fator."""
import hashlib
from datetime import timedelta
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from . import auditoria, totp
from .models import Usuario

MAX_FALHAS, BLOQUEIO = 5, timedelta(minutes=15)


def papel(*papeis):
    def deco(view):
        @login_required
        @wraps(view)
        def interna(request, *a, **k):
            if request.user.papel not in papeis:
                auditoria.registrar("acesso.negado", request=request, objeto=request.path)
                raise PermissionDenied
            return view(request, *a, **k)

        return interna

    return deco


def excedeu(grupo, chave, limite, segundos):
    """Conta uma tentativa e informa se passou do limite na janela."""
    k = "lim:" + hashlib.sha256(f"{grupo}|{chave}".encode()).hexdigest()
    if cache.add(k, 1, segundos):
        return False
    try:
        return cache.incr(k) > limite
    except ValueError:
        return False


def bloqueado(usuario):
    return bool(usuario.bloqueado_ate and usuario.bloqueado_ate > timezone.now())


@transaction.atomic
def contar_falha(usuario_id):
    u = Usuario.objects.select_for_update().get(pk=usuario_id)
    u.falhas += 1
    if u.falhas >= MAX_FALHAS:
        u.falhas, u.bloqueado_ate = 0, timezone.now() + BLOQUEIO
        auditoria.registrar("conta.bloqueada", ator=u.username, detalhe="excesso de tentativas")
    u.save(update_fields=["falhas", "bloqueado_ate"])


def conferir_segundo_fator(usuario, codigo, exigir_confirmado=True):
    with transaction.atomic():
        u = Usuario.objects.select_for_update().get(pk=usuario.pk)
        if bloqueado(u) or not u.totp_segredo or (exigir_confirmado and not u.totp_confirmado):
            return False
        aceito = totp.conferir(u.totp_segredo, codigo, u.totp_ultimo)
        if aceito:
            u.totp_ultimo, u.falhas, u.totp_confirmado = aceito, 0, True
            u.save(update_fields=["totp_ultimo", "falhas", "totp_confirmado"])
            return True
    contar_falha(usuario.pk)
    return False
