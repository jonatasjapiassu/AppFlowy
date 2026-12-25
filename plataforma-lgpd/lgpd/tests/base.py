import time
from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from lgpd import totp
from lgpd.models import Operacao, Sistema, Solicitacao, Unidade, Usuario, resumo_codigo

CPF = "52998224725"


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.u1 = Unidade.objects.create(sigla="RH", nome="Gestão de Pessoas")
        self.u2 = Unidade.objects.create(sigla="ENS", nome="Ensino")
        P = Usuario.Papel
        self.enc = self.usuario("enc", P.ENCARREGADO)
        self.srv = self.usuario("srv", P.SERVIDOR, self.u1)
        self.outro = self.usuario("outro", P.SERVIDOR, self.u2)
        self.foco = self.usuario("foco", P.PONTO_FOCAL, self.u1)
        self.foco2 = self.usuario("foco2", P.PONTO_FOCAL, self.u2)
        self.suap = Sistema.objects.create(nome="SUAP")
        self.pasta = Sistema.objects.create(nome="Pasta funcional", tipo="FISICO")
        self.pasta.unidades.add(self.u1)
        self.aud = self.usuario("aud", P.AUDITOR)
        self.adm = self.usuario("adm", P.ADMIN)

    def usuario(self, nome, papel, unidade=None):
        u = Usuario(username=nome, nome=f"PESSOA {nome.upper()}", papel=papel, unidade=unidade,
                    totp_segredo=totp.novo_segredo(), totp_confirmado=True)
        u.set_password("senha-bem-longa-1")
        u.save()
        return u

    def como(self, u):
        self.client.force_login(u)
        s = self.client.session
        s["segundo_fator"] = True
        s.save()

    def codigo(self, u):
        """Código válido e ainda não usado."""
        u.refresh_from_db()
        Usuario.objects.filter(pk=u.pk).update(totp_ultimo=0)
        return totp.codigo(u.totp_segredo, int(time.time()) // 30)

    def solicitacao(self, direito="ACESSO", identidade=True, dias=0, **k):
        criada = timezone.now() - timedelta(days=dias)
        from lgpd.prazos import prazo_solicitacao

        s = Solicitacao(direito=direito, nome="MARIA DAS DORES", cpf=CPF, email="maria@example.org", descricao="Quero saber.",
                        codigo_hash=resumo_codigo("segredo"), criada_em=criada, prazo=prazo_solicitacao(direito, timezone.localdate(criada)), **k)
        if identidade:
            s.identidade_em, s.identidade_por, s.identidade_metodo, s.status = timezone.now(), self.enc, "SUAP", "EM_ANALISE"
        s.save()
        return s

    def operacao(self, **k):
        padrao = dict(
            nome="Folha", unidade=self.u1, gestor_responsavel="Diretoria de Gestão de Pessoas",
            finalidade="Pagar a remuneração mensal dos servidores ativos", previsao_legal="Lei própria",
            procedimentos="Cadastro e cálculo", sistema="SUAP", categorias_titulares=["Servidores"], dados_comuns="Nome e conta",
            justificativa_necessidade="Conta para depósito", base_art7="II", prazo_retencao="Conforme tabela", destinacao="OBRIGACAO",
            medidas_seguranca=["Registro de acessos"], criado_por=self.srv,
        )
        return Operacao.objects.create(**(padrao | k))
