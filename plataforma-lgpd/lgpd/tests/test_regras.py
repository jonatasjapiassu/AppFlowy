from datetime import date, datetime

from django.db import DatabaseError, connection, transaction
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from lgpd import auditoria, documentos, prazos, regras, totp
from lgpd.minutas import CATALOGO
from lgpd.models import Documento, Incidente, RegistroAuditoria, Solicitacao

from .base import CPF, Base


class Prazos(SimpleTestCase):
    def test_vence_em_dia_util_e_exclui_o_dia_do_comeco(self):
        self.assertEqual(prazos.prazo_solicitacao("ACESSO", date(2026, 3, 2)), date(2026, 3, 17))
        # 10 dias a partir de 04/03/2026 cairia no sábado 14/03
        self.assertEqual(prazos.prazo_solicitacao("CORRECAO", date(2026, 3, 4)), date(2026, 3, 16))

    @override_settings(FERIADOS=["2026-03-17"])
    def test_feriado_empurra_o_vencimento(self):
        self.assertEqual(prazos.prazo_solicitacao("ACESSO", date(2026, 3, 2)), date(2026, 3, 18))

    def test_feriado_nacional_nao_conta(self):
        self.assertEqual(prazos.somar_dias_uteis(date(2026, 12, 24), 5), date(2027, 1, 4))

    def test_incidente_conta_tres_dias_uteis(self):
        sexta = timezone.make_aware(datetime(2026, 3, 6, 22, 0))
        self.assertEqual(prazos.prazo_incidente(sexta), date(2026, 3, 11))

    def test_so_os_demais_direitos_prorrogam(self):
        self.assertFalse(prazos.admite_prorrogacao("ACESSO"))
        self.assertTrue(prazos.admite_prorrogacao("ELIMINACAO"))


class SegundoFator(SimpleTestCase):
    def test_vetor_da_rfc_6238(self):
        segredo = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        self.assertEqual(totp.codigo(segredo, 59 // 30), "287082")
        self.assertEqual(totp.codigo(segredo, 1111111109 // 30), "081804")

    def test_codigo_nao_se_repete(self):
        s = totp.novo_segredo()
        c = totp.codigo(s, 100)
        aceito = totp.conferir(s, c, 0, agora=3000)
        self.assertEqual(aceito, 100)
        self.assertIsNone(totp.conferir(s, c, aceito, agora=3000))


class Cifra(Base):
    def test_dado_pessoal_nao_fica_legivel_no_banco(self):
        s = self.solicitacao()
        with connection.cursor() as c:
            c.execute("SELECT nome, cpf, email, descricao FROM lgpd_solicitacao WHERE id=%s", [s.pk])
            linha = " ".join(c.fetchone())
        for claro in ("MARIA", CPF, "maria@", "Quero"):
            self.assertNotIn(claro, linha)
        self.assertEqual(Solicitacao.objects.get(pk=s.pk).cpf, CPF)


class Trilha(Base):
    def test_banco_recusa_alterar_e_apagar(self):
        r = auditoria.registrar("teste")
        for sql in ("UPDATE lgpd_registroauditoria SET ator='x' WHERE id=%s", "DELETE FROM lgpd_registroauditoria WHERE id=%s"):
            with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
                c.execute(sql, [r.pk])

    def test_cadeia_acusa_adulteracao_mesmo_sem_o_gatilho(self):
        for n in range(3):
            auditoria.registrar(f"a{n}")
        self.assertTrue(auditoria.verificar()[0])
        r = RegistroAuditoria.objects.order_by("id")[1]
        with connection.cursor() as c:
            if connection.vendor == "sqlite":
                c.execute("DROP TRIGGER trilha_sem_update")
            else:
                c.execute("ALTER TABLE lgpd_registroauditoria DISABLE TRIGGER USER")
            c.execute("UPDATE lgpd_registroauditoria SET ator='outro' WHERE id=%s", [r.pk])
        self.assertFalse(auditoria.verificar()[0])

    def test_cadeia_acusa_corte_do_fim(self):
        auditoria.registrar("a")
        auditoria.registrar("b")
        with connection.cursor() as c:
            if connection.vendor == "sqlite":
                c.execute("DROP TRIGGER trilha_sem_delete")
            else:
                c.execute("ALTER TABLE lgpd_registroauditoria DISABLE TRIGGER USER")
            c.execute("DELETE FROM lgpd_registroauditoria WHERE id=(SELECT MAX(id) FROM lgpd_registroauditoria)")
        self.assertFalse(auditoria.verificar()[0])


class TravasInventario(Base):
    def assertTrava(self, trecho, **k):
        self.assertTrue(any(trecho in t for t in regras.travas_operacao(self.operacao(**k))), trecho)

    def test_completa_nao_tem_impedimento(self):
        self.assertEqual(regras.travas_operacao(self.operacao()), [])

    def test_travas(self):
        self.assertTrava("Autoridade que decide", gestor_responsavel="")
        self.assertTrava("Descreva a finalidade", finalidade="Diversas")
        self.assertTrava("indique a hipótese do art. 11", dados_sensiveis=["Saúde"])
        self.assertTrava("não sustentam", dados_sensiveis=["Saúde"], base_art7="IX", base_art11="II-a")
        self.assertTrava("Legítimo interesse exige", base_art7="IX")
        self.assertTrava("melhor interesse", trata_adolescentes=True)
        self.assertTrava("consentimento do responsável", trata_criancas=True)
        self.assertTrava("art. 26, § 1º", compartilha=True, compartilhado_com="Empresa X", destinatario_privado=True)
        self.assertTrava("art. 33", transferencia_internacional=True)
        self.assertTrava("relatório de impacto", monitoramento=True)

    def test_ripd_assinado_libera(self):
        o = self.operacao(monitoramento=True)
        Documento.objects.create(modelo="ripd", titulo="RIPD", operacao=o, autor=self.enc, status="ASSINADO")
        self.assertEqual(regras.travas_operacao(o), [])


class TravasIncidente(Base):
    def incidente(self, **k):
        padrao = dict(titulo="Vazamento", tipo="CONFIDENCIALIDADE", ciencia_em=timezone.now(), descricao="x", natureza_dados="x",
                      titulares="10", total_titulares="100", medidas_previas="x", medidas_adotadas="x", riscos="x",
                      justificativa_risco="x", risco_relevante=False, criado_por=self.enc)
        return Incidente.objects.create(**(padrao | k))

    def test_sem_risco_relevante_encerra_com_justificativa(self):
        self.assertEqual(regras.travas_incidente(self.incidente()), [])
        self.assertTrue(regras.travas_incidente(self.incidente(justificativa_risco="")))

    def test_conclusao_contraditoria_e_barrada(self):
        t = regras.travas_incidente(self.incidente(afeta_direitos=True, criterios=["Dados financeiros"]))
        self.assertTrue(any("contradiz" in x for x in t))

    def test_risco_relevante_exige_comunicacoes(self):
        t = " ".join(regras.travas_incidente(self.incidente(risco_relevante=True)))
        for trecho in ("à ANPD", "aos titulares", "Assine as comunicações"):
            self.assertIn(trecho, t)

    def test_atraso_exige_motivo(self):
        t = regras.travas_incidente(self.incidente(
            risco_relevante=True, ciencia_em=timezone.now() - timezone.timedelta(days=30), comunicado_anpd_em=timezone.now(), protocolo_anpd="1"))
        self.assertTrue(any("motivos da demora" in x for x in t))


class Minutas(Base):
    def alvo(self, m):
        if m.contexto == "solicitacao":
            return {"solicitacao": self.solicitacao(m.direitos[0] if m.direitos else "ELIMINACAO")}
        if m.contexto == "operacao":
            return {"operacao": self.operacao(base_art7="I")}
        if m.contexto == "incidente":
            return {"incidente": Incidente.objects.create(
                titulo="V", tipo="INTEGRIDADE", ciencia_em=timezone.now(), descricao="D", natureza_dados="N", titulares="T", total_titulares="9",
                medidas_previas="P", medidas_adotadas="A", riscos="R", risco_relevante=True, criado_por=self.enc)}
        return {}

    def test_toda_minuta_preenchida_monta_e_gera_pdf(self):
        for m in CATALOGO:
            with self.subTest(m.chave):
                dados = {}
                for c in m.campos:
                    dados[c.nome] = c.opcoes[0][0] if c.tipo == "escolha" else "2026-03-02" if c.tipo == "data" else f"valor {{x}} de {c.nome} <b>&"
                doc = Documento(modelo=m.chave, titulo=m.titulo, dados=dados, autor=self.enc, **self.alvo(m))
                self.assertEqual(documentos.travas(doc), [])
                conteudo = documentos.montar(doc)
                self.assertGreater(len(conteudo["paragrafos"]), 2)
                self.assertTrue(documentos.gerar_pdf(doc, conteudo).startswith(b"%PDF-"))
                vazio = Documento(modelo=m.chave, titulo=m.titulo, dados={}, autor=self.enc, **self.alvo(m))
                documentos.montar(vazio)
                if any(c.obrigatorio and not c.quando for c in m.campos):
                    self.assertTrue(documentos.travas(vazio))

    def test_campo_escondido_nao_entra_no_texto(self):
        doc = Documento(modelo="resposta_acesso", solicitacao=self.solicitacao(), autor=self.enc,
                        dados={"existe": "NAO", "locais": "SUAP", "dados": "SEGREDO"})
        self.assertNotIn("SEGREDO", str(documentos.montar(doc)))

    def test_consentimento_so_onde_ele_e_a_base(self):
        doc = Documento(modelo="termo_consentimento", operacao=self.operacao(), autor=self.enc, dados={"consequencia": "x", "revogar": "x"})
        self.assertTrue(any("não se fundamenta no consentimento" in t for t in documentos.travas(doc)))

    def test_nome_proprio(self):
        self.assertEqual(documentos.nome_proprio("MARIA DAS DORES"), "Maria das Dores")
