"""Trilha de auditoria encadeada por HMAC.

Cada registro carrega o elo do anterior. Alterar, apagar ou inserir uma linha no meio quebra a
conferência, e refazer a cadeia exige a CHAVE_AUDITORIA, que não fica no banco.
Regra: nunca gravar dado pessoal de titular em `detalhe`. Use protocolo, código ou identificador.
"""
import json

from django.db import transaction
from django.utils import timezone

from .cifra import hmac_hex
from .models import CabecaTrilha, RegistroAuditoria


def _elo(r):
    corpo = [r.anterior, r.quando.isoformat(), r.ator, r.ip, r.acao, r.objeto, r.detalhe]
    return hmac_hex(json.dumps(corpo, ensure_ascii=False))


@transaction.atomic
def registrar(acao, *, request=None, ator=None, objeto="", detalhe=""):
    if request is not None:
        ator = ator or (request.user.get_username() if request.user.is_authenticated else "público")
        ip = getattr(request, "ip", "")
    else:
        ator, ip = ator or "sistema", ""
    cabeca = CabecaTrilha.objects.select_for_update().get(pk=1)
    r = RegistroAuditoria(
        quando=timezone.now(), ator=str(ator), ip=ip, acao=acao, objeto=str(objeto)[:120],
        detalhe=detalhe, anterior=cabeca.elo,
    )
    r.elo = _elo(r)
    r.save(force_insert=True)
    cabeca.elo, cabeca.total = r.elo, cabeca.total + 1
    cabeca.save()
    return r


def verificar():
    """Devolve (íntegra?, total conferido, mensagem)."""
    anterior, total = "0" * 64, 0
    for r in RegistroAuditoria.objects.order_by("id").iterator():
        if r.anterior != anterior or r.elo != _elo(r):
            return False, total, f"A cadeia se rompe no registro {r.pk}."
        anterior, total = r.elo, total + 1
    cabeca = CabecaTrilha.objects.get(pk=1)
    if (cabeca.elo, cabeca.total) != (anterior, total):
        return False, total, "O fim da cadeia não confere: há registros removidos ou acrescentados."
    return True, total, "Trilha íntegra."
