from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from lgpd.models import Diligencia, Solicitacao
from lgpd.servicos import avisar


class Command(BaseCommand):
    help = "Avisa o encarregado sobre prazos próximos ou vencidos. Agende uma vez por dia."

    def handle(self, *a, **o):
        limite = timezone.localdate() + timedelta(days=3)
        linhas = [f"Solicitação {s.protocolo}: {s.prazo:%d/%m/%Y}" for s in Solicitacao.objects.filter(prazo__lte=limite).exclude(status="CONCLUIDA")]
        linhas += [f"Diligência de {d.unidade.sigla} na solicitação {d.solicitacao.protocolo}: {d.prazo:%d/%m/%Y}"
                   for d in Diligencia.objects.filter(prazo__lte=limite, respondida_em=None).select_related("unidade", "solicitacao")]
        if linhas:
            avisar(settings.INSTITUICAO["encarregado_email"], "Prazos próximos ou vencidos na plataforma LGPD", "\n".join(linhas))
        self.stdout.write(f"{len(linhas)} prazo(s) avisado(s).")
