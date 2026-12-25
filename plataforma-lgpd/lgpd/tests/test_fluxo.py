import hashlib
import json
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from lgpd import auditoria, documentos
from lgpd.models import Documento, Operacao, RegistroAuditoria, Solicitacao, TokenAPI, Usuario

from .base import CPF, Base

PEDIDO = {"direito": "ACESSO", "nome": "Maria das Dores", "cpf": "529.982.247-25", "email": "maria@example.org",
          "descricao": "Quais dados existem?", "formato": "ELETRONICO", "ciencia": "on"}


class Atendimento(Base):
    def post(self, nome, *args, **dados):
        return self.client.post(reverse(nome, args=args), dados, follow=True)

    def test_do_pedido_a_resposta_assinada(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post("/solicitar/", PEDIDO)
        s, codigo = Solicitacao.objects.get(), r.context["codigo"]
        self.assertContains(r, codigo)
        self.assertEqual(len(mail.outbox), 2)
        for m in mail.outbox:
            for sigiloso in (codigo, "Maria", CPF, "Quais dados"):
                self.assertNotIn(sigiloso, m.subject + m.body)

        self.como(self.enc)
        # Diligência e conclusão barradas antes da conferência de identidade
        self.post("abrir_diligencia", s.pk, unidade=self.u1.pk, pergunta="Localizar", prazo=timezone.localdate())
        self.assertFalse(s.diligencias.exists())
        self.assertContains(self.post("concluir", s.pk, resultado="ATENDIDA"), "Confira a identidade")
        self.post("conferir_identidade", s.pk, metodo="SUAP")
        self.post("abrir_diligencia", s.pk, unidade=self.u1.pk, pergunta="Localizar", prazo=timezone.localdate())
        d = s.diligencias.get()

        self.como(self.outro)
        self.assertEqual(self.client.get(reverse("diligencia", args=[d.pk])).status_code, 403)
        self.como(self.srv)
        r = self.client.get(reverse("diligencia", args=[d.pk]))
        self.assertNotContains(r, CPF)
        self.post("diligencia", d.pk, localizou="SIM", sistemas="SUAP", resposta="Há cadastro funcional.")

        self.como(self.enc)
        self.post("novo_documento", modelo="resposta_acesso", alvo=s.pk)
        doc = Documento.objects.get()
        r = self.post("assinar_documento", doc.codigo, ciencia="on", codigo_2f=self.codigo(self.enc))
        self.assertContains(r, "Preencha o campo")
        self.post("documento", doc.codigo, existe="SIM", locais="SUAP", dados="Nome e matrícula", origem="Posse",
                  finalidade="Vínculo", criterios="Lei", guarda="Conforme tabela")
        self.assertContains(self.post("concluir", s.pk, resultado="ATENDIDA"), "Assine ao menos um documento")
        self.post("assinar_documento", doc.codigo, ciencia="on", codigo_2f="000000")
        doc.refresh_from_db()
        self.assertEqual(doc.status, "RASCUNHO")
        self.post("assinar_documento", doc.codigo, ciencia="on", codigo_2f=self.codigo(self.enc))
        doc.refresh_from_db()
        self.assertEqual(doc.status, "ASSINADO")
        self.assertTrue(documentos.integro(doc))
        # Assinado não muda mais
        self.post("documento", doc.codigo, existe="NAO", locais="Nenhum")
        doc.refresh_from_db()
        self.assertEqual(doc.dados["existe"], "SIM")
        self.assertContains(self.post("concluir", s.pk, resultado="NEGADA"), "exige a minuta correspondente")
        self.post("concluir", s.pk, resultado="ATENDIDA")
        s.refresh_from_db()
        self.assertEqual(s.status, "CONCLUIDA")
        self.assertEqual(self.client.post(reverse("anotar", args=[s.pk]), {"texto": "x"}).status_code, 403)

        self.client.logout()
        r = self.client.post("/acompanhar/", {"protocolo": s.protocolo, "codigo": codigo}, follow=True)
        self.assertContains(r, doc.codigo)
        pdf = self.client.get(reverse("pdf_titular", args=[doc.codigo])).content
        self.assertEqual(hashlib.sha256(pdf).hexdigest(), doc.hash_pdf)
        r = self.client.post("/validar/", {"codigo": doc.codigo})
        self.assertContains(r, "autêntico e íntegro")
        self.assertNotContains(r, "Dores")
        self.assertTrue(auditoria.verificar()[0])
        self.assertNotIn(CPF, " ".join(RegistroAuditoria.objects.values_list("detalhe", flat=True)))

    def test_adulteracao_do_documento_e_acusada(self):
        doc = Documento.objects.create(modelo="orientacao", titulo="O", autor=self.enc, dados={
            "destino": "ANA", "cargo": "RH", "situacao": "s", "fundamento": "f", "orientacao": "o", "prazo": "2026-03-02"})
        self.como(self.enc)
        self.post("assinar_documento", doc.codigo, ciencia="on", codigo_2f=self.codigo(self.enc))
        doc.refresh_from_db()
        doc.conteudo["paragrafos"][0] = "outro"
        doc.save()
        self.assertContains(self.client.post("/validar/", {"codigo": doc.codigo}), "foi alterado")

    def test_prorrogacao(self):
        self.como(self.enc)
        for direito, assina in (("ACESSO", False), ("ELIMINACAO", True)):
            s = self.solicitacao(direito)
            antes = s.prazo
            doc = Documento.objects.create(modelo="prorrogacao", titulo="P", solicitacao=s, autor=self.enc, dados={"justificativa": "Volume"})
            self.post("assinar_documento", doc.codigo, ciencia="on", codigo_2f=self.codigo(self.enc))
            s.refresh_from_db()
            self.assertEqual(s.prorrogada, assina)
            self.assertEqual(s.prazo > antes, assina)
        self.assertTrue(any("já foi prorrogado" in t for t in documentos.travas(
            Documento(modelo="prorrogacao", solicitacao=s, autor=self.enc, dados={"justificativa": "x"}))))

    def test_consulta_com_codigo_errado_ou_em_excesso(self):
        s = self.solicitacao()
        for _ in range(10):
            self.assertContains(self.client.post("/acompanhar/", {"protocolo": s.protocolo, "codigo": "errado"}), "não confere")
        r = self.client.post("/acompanhar/", {"protocolo": s.protocolo, "codigo": "segredo"})
        self.assertContains(r, "Muitas tentativas")

    def test_titular_nao_baixa_documento_alheio(self):
        a, b = self.solicitacao(), self.solicitacao()
        doc = Documento.objects.create(modelo="resposta_acesso", titulo="R", solicitacao=b, autor=self.enc, status="ASSINADO", pdf=b"%PDF-")
        self.client.post("/acompanhar/", {"protocolo": a.protocolo, "codigo": "segredo"})
        self.assertEqual(self.client.get(reverse("pdf_titular", args=[doc.codigo])).status_code, 404)

    def test_pedido_invalido(self):
        for troca in ({"cpf": "11111111111"}, {"email": "x"}, {"ciencia": ""}, {"site": "robô"}, {"por_representante": "on"}):
            self.client.post("/solicitar/", PEDIDO | troca)
        self.assertFalse(Solicitacao.objects.exists())

    def test_cpf_completo_exige_motivo(self):
        s = self.solicitacao()
        self.como(self.enc)
        self.assertNotContains(self.post("revelar_cpf", s.pk, motivo=""), CPF)
        self.assertContains(self.post("revelar_cpf", s.pk, motivo="Busca no arquivo físico"), CPF)
        self.assertNotContains(self.client.get(reverse("solicitacao", args=[s.pk])), CPF)
        self.assertTrue(RegistroAuditoria.objects.filter(acao="cpf.revelado").exists())

    def test_expurgo(self):
        from django.core.management import call_command

        s = self.solicitacao()
        s.status, s.concluida_em = "CONCLUIDA", timezone.now() - timedelta(days=4000)
        s.save()
        with override_settings(RETENCAO_SOLICITACAO_ANOS=5):
            call_command("expurgar", stdout=open("/dev/null", "w"))
            s.refresh_from_db()
            self.assertEqual(s.cpf, CPF)
            call_command("expurgar", "--executar", stdout=open("/dev/null", "w"))
        s.refresh_from_db()
        self.assertEqual((s.cpf, s.nome), ("", ""))


class Inventario(Base):
    def test_unidade_envia_encarregado_valida_portal_publica(self):
        o = self.operacao(base_art7="")
        self.como(self.outro)
        self.assertEqual(self.client.get(reverse("operacao", args=[o.pk])).status_code, 404)
        self.como(self.srv)
        url = reverse("tramitar_operacao", args=[o.pk])
        self.assertEqual(self.client.post(url, {"acao": "homologar"}).status_code, 403)
        self.client.post(url, {"acao": "enviar"})
        self.como(self.enc)
        self.assertContains(self.client.post(url, {"acao": "homologar"}, follow=True), "Preencha o campo")
        self.assertNotContains(self.client.get("/transparencia/"), "Folha")
        Operacao.objects.filter(pk=o.pk).update(base_art7="II")
        self.client.post(url, {"acao": "homologar"})
        self.assertContains(self.client.get("/transparencia/"), "Folha")
        # Edição posterior não altera o que está publicado
        Operacao.objects.filter(pk=o.pk).update(nome="Nome novo")
        self.assertNotContains(self.client.get("/transparencia/"), "Nome novo")

    def test_formulario_salva_incompleto(self):
        self.como(self.srv)
        r = self.client.post(reverse("nova_operacao"), {"nome": "Matrícula", "unidade": self.u1.pk}, follow=True)
        self.assertContains(r, "O que impede a validação")
        self.client.post(reverse("nova_operacao"), {"nome": "Alheia", "unidade": self.u2.pk})
        self.assertFalse(Operacao.objects.filter(nome="Alheia").exists())


class Acesso(Base):
    PAGINAS = {
        "ENCARREGADO": ["solicitacoes", "inventario", "incidentes", "novo_incidente", "catalogo", "trilha", "nova_operacao"],
        "SERVIDOR": ["inventario", "nova_operacao"],
        "AUDITOR": ["inventario", "trilha", "exportar_trilha"],
        "ADMIN": ["usuarios", "tokens", "novo_usuario"],
    }

    def test_matriz_de_papeis(self):
        todas = {p for ps in self.PAGINAS.values() for p in ps}
        for u in (self.enc, self.srv, self.aud, self.adm):
            self.como(u)
            self.assertEqual(self.client.get("/painel/").status_code, 200)
            for p in todas:
                permitida = p in self.PAGINAS[u.papel] or (u.encarregado and p == "exportar_trilha")
                self.assertEqual(self.client.get(reverse(p)).status_code, 200 if permitida else 403, (u.papel, p))

    def test_segundo_fator_e_obrigatorio(self):
        self.client.post("/entrar/", {"usuario": "enc", "senha": "senha-bem-longa-1"})
        self.assertRedirects(self.client.get("/solicitacoes/"), "/segundo-fator/")
        self.client.post("/segundo-fator/", {"codigo": self.codigo(self.enc)})
        self.assertEqual(self.client.get("/solicitacoes/").status_code, 200)

    def test_conta_bloqueia_apos_cinco_erros(self):
        for _ in range(5):
            self.client.post("/entrar/", {"usuario": "enc", "senha": "errada"})
        self.client.post("/entrar/", {"usuario": "enc", "senha": "senha-bem-longa-1"})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_paginas_publicas_e_cabecalhos(self):
        for url in ("/", "/solicitar/", "/acompanhar/", "/transparencia/", "/privacidade/", "/validar/", "/entrar/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertIn("default-src 'none'", r["Content-Security-Policy"])
            self.assertEqual(r["Cache-Control"], "no-store")
            self.assertNotRegex(r.content.decode(), r"<script>|style=|onclick=")

    def test_admin_nao_se_exclui_e_cadastra(self):
        self.como(self.adm)
        self.client.post(reverse("novo_usuario"), {"username": "123", "nome": "Novo", "papel": "SERVIDOR", "is_active": "on"})
        self.assertTrue(Usuario.objects.filter(username="123").exists())
        self.client.post(reverse("editar_usuario", args=[self.adm.pk]), {"username": "adm", "nome": "A", "papel": "SERVIDOR", "is_active": "on"})
        self.adm.refresh_from_db()
        self.assertEqual(self.adm.papel, "ADMIN")


SUAP = {**settings.SUAP, "url": "https://suap.example", "client_id": "id", "client_secret": "s", "caminho_usuario": "/api/rh/eu/", "pkce": False}


@override_settings(SUAP=SUAP)
class LoginSuap(Base):
    def entrar(self, matricula, estado=None):
        self.client.post("/entrar/suap/")
        estado = estado or self.client.session["suap"]["estado"]
        with patch("lgpd.suap._json", side_effect=[{"access_token": "t"}, {"identificacao": matricula}]):
            return self.client.get("/entrar/suap/retorno/", {"code": "c", "state": estado})

    def test_so_entra_quem_foi_cadastrado_e_ainda_com_segundo_fator(self):
        self.entrar("estudante")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.entrar("enc"), "/segundo-fator/")
        self.assertRedirects(self.client.get("/painel/"), "/segundo-fator/")

    def test_estado_forjado_e_recusado(self):
        self.entrar("enc", estado="forjado")
        self.assertNotIn("_auth_user_id", self.client.session)


class API(Base):
    def token(self, escopos, dias=10):
        TokenAPI.objects.create(nome=f"s{TokenAPI.objects.count()}", resumo=hashlib.sha256(b"abc").hexdigest(), escopos=escopos,
                                expira_em=timezone.localdate() + timedelta(days=dias))
        return {"HTTP_AUTHORIZATION": "Bearer abc"}

    def test_cria_e_consulta(self):
        h = self.token(["solicitacoes:criar", "solicitacoes:ler"])
        corpo = {k: v for k, v in PEDIDO.items()} | {"ciencia": True}
        r = self.client.post("/api/v1/solicitacoes", json.dumps(corpo), content_type="application/json", **h)
        self.assertEqual(r.status_code, 201, r.content)
        r2 = self.client.get(f"/api/v1/solicitacoes/{r.json()['protocolo']}", **h)
        self.assertEqual(r2.json()["situacao"], "RECEBIDA")
        self.assertNotIn("Maria", r2.content.decode())
        self.assertEqual(self.client.get("/api/v1/inventario", **h).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/solicitacoes", "[]", content_type="application/json", **h).status_code, 400)
        self.assertEqual(self.client.post("/api/v1/solicitacoes", "{}", content_type="application/json", **h).status_code, 422)

    def test_sem_token_ou_vencido(self):
        self.assertEqual(self.client.get("/api/v1/inventario").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/inventario", **self.token(["inventario:ler"], dias=-1)).status_code, 401)
