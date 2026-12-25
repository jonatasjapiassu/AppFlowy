from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from lgpd import auditoria
from lgpd.forms import PISTAS
from lgpd.models import Solicitacao


class Command(BaseCommand):
    help = "Elimina os dados pessoais das solicitações cujo prazo de guarda terminou. Sem --executar, só lista."

    def add_arguments(self, p):
        p.add_argument("--executar", action="store_true")

    def handle(self, *a, **o):
        anos = settings.RETENCAO_SOLICITACAO_ANOS
        if not anos:
            raise CommandError("Defina RETENCAO_SOLICITACAO_ANOS conforme a tabela de temporalidade da instituição.")
        qs = Solicitacao.objects.filter(status="CONCLUIDA", expurgada_em=None, concluida_em__lt=timezone.now() - timedelta(days=anos * 365.25))
        for s in qs:
            self.stdout.write(s.protocolo)
            if o["executar"]:
                self.eliminar(s)
        self.stdout.write(f"{'Eliminadas' if o['executar'] else 'A eliminar'}: {len(qs)}.")

    @transaction.atomic
    def eliminar(self, s):
        """Permanecem protocolo, direito, datas, resultado e os resumos dos documentos, para prestação de contas."""
        s.nome = s.cpf = s.email = s.representante = s.descricao = ""
        for pista in PISTAS:
            setattr(s, pista, None if pista == "campus" else "")
        s.expurgada_em = timezone.now()
        s.save()
        s.andamentos.all().delete()
        s.diligencias.all().delete()
        for d in s.documentos.all():
            d.dados, d.conteudo, d.pdf, d.pdf_externo = {}, {}, b"", b""
            d.save()
        auditoria.registrar("solicitacao.expurgada", ator="console", objeto=f"solicitação {s.protocolo}")
