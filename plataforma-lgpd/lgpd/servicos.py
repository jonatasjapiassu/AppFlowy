"""Operações usadas tanto pelo portal quanto pela API."""
import logging
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from . import auditoria, prazos
from .models import Andamento, resumo_codigo

log = logging.getLogger(__name__)


def avisar(destino, assunto, texto):
    """A mensagem não leva dado pessoal nem o teor do pedido. Falha de e-mail não desfaz o ato."""
    try:
        send_mail(assunto, texto, None, [destino])
    except Exception:
        log.exception("Falha ao enviar aviso por e-mail")


def avisar_titular(s):
    transaction.on_commit(lambda: avisar(
        s.email, f"Protocolo {s.protocolo}: há novidade no seu pedido",
        f"Houve andamento no pedido de protocolo {s.protocolo}.\n\n"
        f"Consulte em {settings.URL_PUBLICA}/acompanhar/ com o protocolo e o código de acesso que você recebeu ao registrar.\n\n"
        "Nunca pedimos senha nem documento por e-mail.",
    ))


@transaction.atomic
def registrar_solicitacao(form, *, request, origem="Portal", ator=None):
    """Devolve (solicitação, código de acesso). O código só existe aqui; o banco guarda o resumo."""
    codigo = secrets.token_hex(16)
    s = form.save(commit=False)
    s.codigo_hash, s.origem = resumo_codigo(codigo), origem
    s.prazo = prazos.prazo_solicitacao(s.direito, timezone.localdate(s.criada_em))
    s.save()
    Andamento.objects.create(solicitacao=s, texto="Solicitação registrada.", publico=True)
    auditoria.registrar("solicitacao.registrada", request=request, ator=ator, objeto=f"solicitação {s.protocolo}",
                        detalhe=f"direito={s.direito} prazo={s.prazo} origem={origem}")
    avisar_titular(s)
    transaction.on_commit(lambda: avisar(
        settings.INSTITUICAO["encarregado_email"], f"Nova solicitação de titular: {s.protocolo}",
        f"Prazo de resposta: {s.prazo:%d/%m/%Y}. Acesse {settings.URL_PUBLICA}/painel/."))
    return s, codigo
