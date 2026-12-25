import hashlib
import json
from datetime import date, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from lgpd import normas, prazos
from lgpd.models import ConferenciaNorma, Diligencia, Incidente, Sistema, Solicitacao, TokenAPI, Unidade, Usuario

from .base import CPF, Base
from .test_fluxo import PEDIDO


class PontosFocais(Base):
    def demanda(self, **k):
        s = self.solicitacao(matricula="MAT-77", nome_mae="JOANA SIGILOSA", telefone="65 90000-0000", curso_setor="Agropecuária")
        return Diligencia.objects.create(solicitacao=s, unidade=self.u1, prazo=timezone.localdate(), **k)

    def test_painel_mostra_so_a_propria_unidade(self):
        d = self.demanda()
        self.como(self.foco)
        self.assertContains(self.client.get("/painel/"), d.solicitacao.protocolo)
        self.como(self.foco2)
        self.assertNotContains(self.client.get("/painel/"), d.solicitacao.protocolo)
        sem_unidade = self.usuario("solto", Usuario.Papel.PONTO_FOCAL)
        self.como(sem_unidade)
        self.assertNotContains(self.client.get("/painel/"), d.solicitacao.protocolo)
        self.assertEqual(self.client.get(reverse("diligencia", args=[d.pk])).status_code, 403)

    def test_unidade_ve_so_os_dados_liberados(self):
        d = self.demanda(dados_busca=["matricula"])
        self.como(self.foco)
        r = self.client.get(reverse("diligencia", args=[d.pk]))
        self.assertContains(r, "MAT-77")
        self.assertContains(r, "Agropecuária")
        for oculto in ("JOANA", "90000-0000", CPF, "maria@example.org"):
            self.assertNotContains(r, oculto)

    def test_varias_unidades_e_devolucao(self):
        s = self.solicitacao()
        self.como(self.enc)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("abrir_diligencia", args=[s.pk]), {
                "unidades": [self.u1.pk, self.u2.pk], "providencia": "LOCALIZAR", "dados_busca": ["cpf"], "prazo": timezone.localdate()})
        self.assertEqual(s.diligencias.count(), 2)
        self.assertEqual(s.diligencias.first().dados_busca, ["cpf"])
        d = s.diligencias.get(unidade=self.u2)
        self.como(self.foco2)
        self.client.post(reverse("diligencia", args=[d.pk]), {f"r_s{self.suap.pk}": "NAO", "medida": "INFORMOU"})
        d.refresh_from_db()
        self.assertEqual(d.localizou, "NAO")  # a pasta da outra unidade não é exigida desta
        self.assertEqual(self.client.post(reverse("devolver_diligencia", args=[d.pk]), {"motivo": "x"}).status_code, 403)
        self.como(self.enc)
        self.client.post(reverse("devolver_diligencia", args=[d.pk]), {"motivo": "Falta o arquivo de 2015."})
        self.como(self.foco2)
        self.assertContains(self.client.get(reverse("diligencia", args=[d.pk])), "Falta o arquivo de 2015.")

    def test_prazo_da_unidade_nao_passa_do_titular(self):
        s = self.solicitacao()
        self.como(self.enc)
        self.client.post(reverse("abrir_diligencia", args=[s.pk]), {"unidades": [self.u1.pk], "providencia": "LOCALIZAR", "prazo": s.prazo + timedelta(days=1)})
        self.assertFalse(s.diligencias.exists())

    def test_aviso_vai_ao_ponto_focal_ou_ao_encarregado(self):
        self.foco.email = "foco@example.org"
        self.foco.save()
        s = self.solicitacao()
        self.como(self.enc)
        self.foco2.delete()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("abrir_diligencia", args=[s.pk]), {"unidades": [self.u1.pk, self.u2.pk], "providencia": "LOCALIZAR", "prazo": timezone.localdate()})
        self.assertIn(["foco@example.org"], [m.to for m in mail.outbox])
        self.assertTrue(any("sem ponto focal" in m.subject for m in mail.outbox))


class Senhas(Base):
    @override_settings(LOGIN_LOCAL=True)
    def test_provisoria_so_serve_para_criar_a_definitiva(self):
        self.como(self.adm)
        self.client.post(reverse("nova_senha", args=[self.foco.pk]))
        self.foco.refresh_from_db()
        self.assertTrue(self.foco.trocar_senha)
        self.assertFalse(self.foco.check_password("senha-bem-longa-1"))
        self.foco.set_password("provisoria-longa-9")
        self.foco.save()
        self.como(self.foco)
        self.assertRedirects(self.client.get("/painel/"), "/senha/")
        nova = {"old_password": "provisoria-longa-9", "new_password1": "Definitiva-muito-longa-3", "new_password2": "Definitiva-muito-longa-3"}
        self.client.post("/senha/", nova)
        self.foco.refresh_from_db()
        self.assertFalse(self.foco.trocar_senha)
        self.como(self.foco)
        self.assertEqual(self.client.get("/painel/").status_code, 200)

    def test_so_o_administrador_redefine(self):
        for u in (self.enc, self.foco, self.srv, self.aud):
            self.como(u)
            self.assertEqual(self.client.post(reverse("nova_senha", args=[self.adm.pk])).status_code, 403)


class Titular(Base):
    def test_pistas_sao_opcionais_e_somem_no_expurgo(self):
        r = self.client.get("/solicitar/")
        self.assertContains(r, "Nenhum é obrigatório")
        self.assertNotContains(r, "Gestão de Pessoas")  # só campus aparece ao público
        self.client.post("/solicitar/", PEDIDO)
        self.assertEqual(Solicitacao.objects.count(), 1)
        self.u1.campus = True
        self.u1.save()
        self.client.post("/solicitar/", PEDIDO | {"campus": self.u1.pk, "matricula": "MAT-1", "nome_mae": "Ana", "atividade_0": ["Evento"], "atividade_1": "Coral"})
        s = Solicitacao.objects.get(campus=self.u1)
        self.assertEqual((s.campus, s.matricula, s.atividade), (self.u1, "MAT-1", "Evento; Coral"))
        Solicitacao.objects.filter(pk=s.pk).update(status="CONCLUIDA", concluida_em=timezone.now() - timedelta(days=9000), criada_em=timezone.now() - timedelta(days=9000))
        with override_settings(RETENCAO_SOLICITACAO_ANOS=5):
            call_command("expurgar", executar=True, stdout=StringIO())
        s.refresh_from_db()
        self.assertEqual((s.campus, s.matricula, s.nome_mae, s.atividade), (None, "", "", ""))


class Cadastros(Base):
    def test_importacao(self):
        self.como(self.adm)
        self.client.post(reverse("importar"), {"linhas": "SISTEMA; Moodle; Aulas\n# nota\nCAMPUS; NTE; Campus Norte\nFISICO; Arquivo geral;\nSISTEMA; SUAP; Gestão"})
        self.assertEqual(Sistema.objects.get(nome="SUAP").descricao, "Gestão")
        self.assertEqual(Sistema.objects.count(), 4)
        self.assertTrue(Unidade.objects.get(sigla="NTE").campus)
        self.client.post(reverse("importar"), {"linhas": "SISTEMA; Novo; x\nerrada"})
        self.assertFalse(Sistema.objects.filter(nome="Novo").exists())

    def test_norma_vencida_alerta_ate_nova_conferencia(self):
        self.como(self.enc)
        with patch.object(normas, "VALIDADE_DIAS", -1):
            self.assertContains(self.client.get("/painel/"), "Confira de novo")
        self.client.post(reverse("normas"), {"norma": "lgpd", "resultado": "Relida, sem mudança."})
        self.assertEqual(ConferenciaNorma.objects.get().por, self.enc)
        self.como(self.aud)
        self.assertEqual(self.client.post(reverse("normas"), {"norma": "lgpd", "resultado": "Relida, sem mudança."}).status_code, 403)

    def test_relogios_do_incidente(self):
        def em(d):
            return timezone.make_aware(datetime(2026, 11, d, 10))
        i = Incidente(ciencia_em=em(9), comunicado_anpd_em=em(12), comunicado_titulares_em=em(30), comunicacao_publica=True)
        limites = [ate for _, ate, _ in prazos.relogios_incidente(i)]
        self.assertEqual(limites[:3], [date(2026, 11, 12), date(2026, 11, 12), date(2026, 11, 17)])
        self.assertEqual(limites[4].month, 3)
        self.assertGreaterEqual(limites[4], date(2027, 2, 28))

    def test_api_aceita_pistas(self):
        self.u1.campus = True
        self.u1.save()
        TokenAPI.objects.create(nome="portal", resumo=hashlib.sha256(b"abc").hexdigest(), escopos=["solicitacoes:criar"], expira_em=timezone.localdate() + timedelta(days=1))

        def enviar(**extra):
            return self.client.post("/api/v1/solicitacoes", json.dumps({k: v for k, v in PEDIDO.items()} | {"ciencia": True} | extra),
                                    content_type="application/json", HTTP_AUTHORIZATION="Bearer abc")

        self.assertEqual(enviar(campus="RH", atividade="Evento; Coral").status_code, 201)
        s = Solicitacao.objects.get()
        self.assertEqual((s.campus, s.atividade), (self.u1, "Evento; Coral"))
        self.assertEqual(enviar(campus="INEXISTENTE").status_code, 422)
