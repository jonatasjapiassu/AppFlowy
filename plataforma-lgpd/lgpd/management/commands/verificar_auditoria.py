from django.core.management.base import BaseCommand, CommandError

from lgpd import auditoria


class Command(BaseCommand):
    help = "Confere a cadeia da trilha de auditoria. Sai com erro se houver ruptura."

    def handle(self, *a, **o):
        integra, total, mensagem = auditoria.verificar()
        if not integra:
            raise CommandError(mensagem)
        self.stdout.write(f"{mensagem} Registros conferidos: {total}. Último elo: {auditoria.CabecaTrilha.objects.get(pk=1).elo}")
