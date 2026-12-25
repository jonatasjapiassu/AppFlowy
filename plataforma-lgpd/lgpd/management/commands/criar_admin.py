import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand

from lgpd import auditoria
from lgpd.models import Usuario


class Command(BaseCommand):
    help = "Cadastra o primeiro administrador técnico. Os demais usuários são cadastrados pela tela."

    def add_arguments(self, p):
        p.add_argument("matricula")
        p.add_argument("nome")
        p.add_argument("--sem-senha", action="store_true", help="Entrará só pelo SUAP")

    def handle(self, *a, **o):
        u = Usuario(username=o["matricula"], nome=o["nome"], papel=Usuario.Papel.ADMIN)
        if o["sem_senha"]:
            u.set_unusable_password()
        else:
            senha = getpass.getpass("Senha: ")
            validate_password(senha, u)
            u.set_password(senha)
        u.save()
        auditoria.registrar("usuario.salvo", ator="console", objeto=f"usuário {u.username}", detalhe="papel=ADMIN")
        self.stdout.write("Administrador criado.")
