"""python -m unittest testes.test_tudo   (todos os nomes e números são fictícios)"""
import http.client
import io
import json
import socket
import subprocess
import sys
import threading
import unittest
import zipfile
from urllib.parse import quote

from anonimizador import cofre, saida, servidor
from anonimizador.leitura import LeituraError, ler
from anonimizador.motor import Caso, Impedimento, restaurar
from anonimizador.perfis import FORCA, PERFIS, CATEGORIAS, cruzar

TEXTO = (
    "NOTÍCIA DE FATO nº 01.2024.00001234-5\n"
    "A vítima, a servidora Marina Lopes Tavares, CPF 529.982.247-25, relatou que, em 12/03/2023, às 14h30, "
    "o investigado Roberto Dias Fontoura, matrícula 1234567, a constrangeu no setor de compras. "
    "Marina apresentou atestado com diagnóstico de depressão. A testemunha Paulo Cezar Brandão confirmou os fatos. "
    "Contato da vítima: marina.tavares@exemplo.com, telefone (61) 99876-5432.\n"
    "Diante disso, Roberto Fontoura foi notificado em 20/04/2023."
)


def caso(perfis=("corregedoria",), texto=TEXTO, **k):
    c = Caso(texto, perfis, **k)
    for e in c.entidades:
        if c.acao(e) == "decidir":
            c.decidir(e.id, "proteger")
    return c


def achar(c, trecho):
    return next(e for e in c.entidades if any(trecho in f for f in e.formas))


class Perfis(unittest.TestCase):
    def test_cruzamento_fica_com_a_acao_mais_forte(self):
        for a in PERFIS:
            for b in PERFIS:
                regras = cruzar([a, b])
                self.assertEqual({k: v[0] for k, v in regras.items()}, {k: v[0] for k, v in cruzar([b, a]).items()})
                for cat, (acao, _) in regras.items():
                    votos = [PERFIS[p].regras[cat] for p in (a, b) if cat in PERFIS[p].regras]
                    if votos:
                        self.assertEqual(FORCA[acao], max(map(FORCA.get, votos)), (a, b, cat))

    def test_nenhuma_combinacao_libera_o_que_e_travado_por_padrao(self):
        travadas = [c for c, v in CATEGORIAS.items() if v[2] == "travar"]
        for a in PERFIS:
            for b in PERFIS:
                r = cruzar([a, b])
                for c in travadas:
                    self.assertEqual(r[c][0], "travar", (a, b, c))

    def test_prescricao_menor_e_saude_juntos(self):
        r = cruzar(["corregedoria", "prescricao", "menor", "saude", "ia_externa"])
        self.assertEqual(r["DATA"][0], "preservar")
        self.assertEqual((r["MENOR"][0], r["SAUDE"][0]), ("travar", "travar"))


class Motor(unittest.TestCase):
    def test_limpa_mantem_a_historia_e_volta(self):
        c = caso(["corregedoria", "assedio_moral", "prescricao", "ia_externa"])
        limpo = c.gerar()
        for dado in ("Marina", "Tavares", "Roberto", "Fontoura", "Brandão", "529.982", "99876", "exemplo.com", "1234567", "depressão"):
            self.assertNotIn(dado, limpo)
        for fica in ("12/03/2023", "20/04/2023", "[VITIMA_1]", "[INVESTIGADO_1]", "[TESTEMUNHA_1]"):
            self.assertIn(fica, limpo)
        self.assertEqual(achar(c, "Roberto Dias").marcador, achar(c, "Roberto Fontoura").marcador)
        volta, estranhos = restaurar(r"O **[INVESTIGADO\_1]** ouviu [VITIMA_1] e [PESSOA_99].", c.correspondencia)
        self.assertEqual(volta, "O **Roberto Dias Fontoura** ouviu Marina Lopes Tavares e [PESSOA_99].")
        self.assertEqual(estranhos, ["[PESSOA_99]"])

    def test_papel_no_caso_vale_mais_que_o_cargo(self):
        for texto, base in {
            "O investigado, o professor Roberto Dias Fontoura, saiu.": "INVESTIGADO",
            "A testemunha servidora Carla Menezes Prado confirmou.": "TESTEMUNHA",
            "A vítima Marina Lopes Tavares e o servidor Roberto Dias Fontoura saíram.": "SERVIDOR",
            "Disse à vítima, o servidor Roberto Dias Fontoura, que sairia.": "SERVIDOR",
        }.items():
            with self.subTest(texto):
                self.assertEqual(Caso(texto).entidades[-1].marcador, f"[{base}_1]")

    def test_trava_exige_confirmacao(self):
        c = caso()
        cpf = achar(c, "529.982")
        with self.assertRaisesRegex(Impedimento, "TRAVA"):
            c.decidir(cpf.id, "manter")
        c.decidir(cpf.id, "manter", confirmo=True)
        self.assertIn("529.982.247-25", c.gerar())

    def test_alerta_sem_decisao_impede_gerar(self):
        c = Caso("Fulano tem 41 anos e mora com a mãe.", ["corregedoria"])
        self.assertTrue(any(c.acao(e) == "decidir" for e in c.entidades))
        with self.assertRaisesRegex(Impedimento, "Falta decidir"):
            c.gerar()

    def test_marcador_do_original_nao_e_reutilizado(self):
        c = caso(texto="Consta [VITIMA_1] nos autos. A vítima Marina Lopes Tavares compareceu.")
        self.assertEqual(achar(c, "Marina").marcador, "[VITIMA_2]")

    def test_unir_duas_pessoas_e_recusar_marcador_de_outro_tipo(self):
        c = caso()
        c.decidir(achar(c, "Brandão").id, marcador="VITIMA_1")
        self.assertEqual(c.gerar().count("[TESTEMUNHA_1]"), 0)
        with self.assertRaises(Impedimento):
            c.decidir(achar(c, "529.982").id, marcador="VITIMA_1")

    def test_protegido_uma_vez_protegido_sempre(self):
        texto = ("NOTÍCIA DE FATO nº 01.2024.00001234-5. O fato ocorreu na Fazenda Experimental Boa Esperança. Nascida em 10/05/1980, "
                 "Carla Menezes Prado voltou à Fazenda Experimental Boa Esperança em 10/05/1980. O usuário carla.prado acessou o IP 177.54.12.9. O fato é grave.")
        c = caso(["publicacao", "seguranca"], texto)
        c.incluir("Fazenda Experimental Boa Esperança", "LOCAL")
        limpo = c.gerar()
        for dado in ("Esperança", "10/05/1980", "carla", "177.54"):
            self.assertNotIn(dado, limpo)
        self.assertIn("O fato é grave", limpo)

    def test_incluir_o_que_passou(self):
        c = caso(texto="O chamado Bigorna esteve no local. Bigorna saiu cedo.")
        c.incluir("Bigorna", "PESSOA")
        self.assertNotIn("Bigorna", c.gerar())

    def test_mesmo_processo_mantem_o_marcador(self):
        a = caso()
        b = caso(texto="Termo de declarações. Compareceu Paulo Cezar Brandão, acompanhado de Marina Lopes Tavares.", correspondencia=a.correspondencia)
        self.assertEqual(achar(b, "Paulo Cezar").marcador, "[TESTEMUNHA_1]")
        self.assertEqual(achar(b, "Marina").marcador, "[VITIMA_1]")


class TodosOsPares(unittest.TestCase):
    def test_conferencia_final_em_cada_documento_com_cada_par_de_perfis(self):
        from itertools import combinations

        from testes import corpus, corpus_conferencia, corpus_inedito
        from testes.medir import ler as sem_marcas
        for nome, fonte in {**corpus.DOCUMENTOS, **corpus_conferencia.DOCUMENTOS, **corpus_inedito.DOCUMENTOS}.items():
            c = Caso(sem_marcas(fonte)[0])
            for par in combinations(PERFIS, 2):
                c.trocar_perfis(par)
                for e in c.entidades:
                    e.decisao = ""
                for e in c.entidades:
                    if c.acao(e) == "decidir":
                        e.decisao = "proteger"
                with self.subTest(nome, par=par):
                    limpo = c.gerar()
                    for e in c.entidades:
                        if e.cat in ("CPF", "SAUDE", "CREDENCIAL", "RG", "CONTA"):
                            self.assertFalse([f for f in e.formas if f in limpo and len(f) > 4])


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def pacote(**partes):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, corpo in partes.items():
            z.writestr(nome.replace("__", "/").replace("_xml", ".xml"), corpo)
    return b.getvalue()


class Leitura(unittest.TestCase):
    def test_docx_com_armadilhas(self):
        def p(t):
            return f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"
        texto, avisos = ler("a.docx", pacote(
            word__document_xml=f"<w:document {W}><w:body><w:p><w:r><w:t>Mari</w:t></w:r><w:r><w:t>na Lopes</w:t></w:r><w:del><w:r><w:delText>APAGADO</w:delText></w:r></w:del></w:p>"
                               f"<w:tbl><w:tr><w:tc>{p('CPF')}</w:tc><w:tc>{p('529.982.247-25')}</w:tc></w:tr></w:tbl><w:p><w:r><w:pict><w:txbxContent>{p('CAIXA')}</w:txbxContent></w:pict></w:r></w:p></w:body></w:document>",
            word__header1_xml=f"<w:hdr {W}>{p('TOPO')}</w:hdr>", word__footer1_xml=f"<w:ftr {W}>{p('PE')}</w:ftr>",
            word__footnotes_xml=f"<w:footnotes {W}>{p('NOTA')}</w:footnotes>", word__comments_xml=f"<w:comments {W}>{p('COMENTARIO')}</w:comments>"))
        for t in ("Marina Lopes", "529.982.247-25", "CAIXA", "TOPO", "PE", "NOTA", "COMENTARIO"):
            self.assertIn(t, texto)
        self.assertNotIn("APAGADO", texto)
        self.assertTrue(any("excluído" in a for a in avisos))

    def test_xlsx_numero_comentario_e_aba_oculta(self):
        import openpyxl
        from openpyxl.comments import Comment
        l = openpyxl.Workbook()
        l.active["A1"], l.active["B1"] = "CPF", 52998224725
        l.active["A1"].comment = Comment("ligar para Marina", "x")
        o = l.create_sheet("Secreta")
        o["A1"], o.sheet_state = "escondido", "hidden"
        b = io.BytesIO()
        l.save(b)
        texto, avisos = ler("p.xlsx", b.getvalue())
        for t in ("52998224725", "ligar para Marina", "escondido"):
            self.assertIn(t, texto)
        self.assertTrue(avisos)
        self.assertNotIn("52998224725", caso(texto=texto).gerar())

    def test_outros_formatos(self):
        ns = 'xmlns:office="urn:o" xmlns:text="urn:t" xmlns:table="urn:b"'
        odt = pacote(content_xml=f"<office:document-content {ns}><office:body><text:p>Marina<text:s/><text:span>Lopes</text:span> disse</text:p>"
                                 "<table:table-row><table:table-cell><text:p>a</text:p></table:table-cell><table:table-cell><text:p>b</text:p></table:table-cell></table:table-row></office:body></office:document-content>")
        pptx = pacote(ppt__slides__slide1_xml='<s xmlns:a="urn:a"><a:p><a:r><a:t>Marina Lopes disse</a:t></a:r></a:p></s>')
        for nome, dados in {
            "a.odt": odt, "a.pptx": pptx, "a.html": b"<style>x{}</style><p>Marina&nbsp;<b>Lopes</b> disse</p><script>oculto</script>",
            "a.rtf": rb"{\rtf1\ansi Marina Lopes disse\par}", "a.txt": "Marina Lopes disse ação".encode("cp1252"), "a.pdf": saida.pdf("Marina Lopes disse"),
        }.items():
            with self.subTest(nome):
                self.assertIn("Marina Lopes disse", ler(nome, dados)[0])

    def test_pdf_so_com_imagem_nao_passa_calado(self):
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (400, 400), "white").save(b, "PDF")
        with self.assertRaisesRegex(LeituraError, "NÃO foram lidas|Não há texto"):
            ler("a.pdf", b.getvalue())

    def test_recusas(self):
        bomba = pacote(word__document_xml=b"0" * (401 * 1024 * 1024))
        xxe = pacote(word__document_xml='<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>')
        for nome, dados in {"a.doc": b"x", "a.exe": b"x", "a.docx": b"nada", "b.docx": bomba, "x.docx": xxe, "v.txt": b"  ", "a.pdf": b"x"}.items():
            with self.subTest(nome), self.assertRaises(LeituraError):
                ler(nome, dados)


class CofreESaida(unittest.TestCase):
    def test_cofre(self):
        mapa = {"[VITIMA_1]": {"cat": "PESSOA", "formas": ["Marina Lopes"]}}
        dados = cofre.fechar(mapa, "senha de teste 1")
        self.assertNotIn(b"Marina", dados)
        self.assertNotIn(b"VITIMA", dados)
        self.assertEqual(cofre.abrir(dados, "senha de teste 1"), mapa)
        for d, s in ((dados, "senha de teste 2"), (dados[:-1] + bytes([dados[-1] ^ 1]), "senha de teste 1"), (dados[:20], "senha de teste 1"), (b"x", "senha de teste 1")):
            with self.assertRaises(cofre.CofreError):
                cofre.abrir(d, s)
        with self.assertRaises(cofre.CofreError):
            cofre.fechar(mapa, "curta")

    def test_saida_so_leva_o_texto_limpo(self):
        for f, gera in saida.FORMATOS.items():
            self.assertIn("[VITIMA_1] & <ação>", ler("s." + f, gera("Olá\n[VITIMA_1] & <ação>"))[0])


class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s, cls.chave = servidor.criar()
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def pedir(self, comando, dados=None, arquivo=None, **cab):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port)
        cab = {"X-Chave": self.chave, **{k.replace("_", "-"): v for k, v in cab.items()}}
        if arquivo is not None:
            cab["X-Dados"] = quote(json.dumps(dados))
        c.request("POST", "/api/" + comando, arquivo if arquivo is not None else json.dumps(dados or {}), cab)
        r = c.getresponse()
        saida_ = r.status, json.loads(r.read())
        c.close()
        return saida_

    def test_recusa_quem_nao_tem_a_chave_ou_vem_de_outro_endereco(self):
        self.assertEqual(self.pedir("catalogo", X_Chave="errada")[0], 403)
        self.assertEqual(self.pedir("catalogo", X_Chave="")[0], 403)
        self.assertEqual(self.pedir("catalogo", Host="site-mau.example")[0], 403)
        self.assertEqual(self.pedir("esquecer")[0], 404)
        self.assertEqual(self.s.server_address[0], "127.0.0.1")
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port)
        c.request("GET", "/../motor.py")
        self.assertEqual(c.getresponse().status, 404)
        c.close()

    def test_fluxo_e_relatorio_sem_dados(self):
        self.pedir("limpar")
        self.assertEqual(self.pedir("gerar")[0], 409)
        st, e = self.pedir("analisar", {"nome": "a.txt", "perfis": ["corregedoria", "prescricao"]}, TEXTO.encode())
        self.assertEqual(st, 200, e)
        self.pedir("decidir", {"ids": [x["id"] for x in e["entidades"] if x["acao"] == "decidir"], "decisao": "proteger"})
        st, g = self.pedir("gerar")
        self.assertEqual(st, 200, g)
        rel = json.dumps(g["relatorio"], ensure_ascii=False)
        for dado in ("Marina", "Roberto", "529", "exemplo.com"):
            self.assertNotIn(dado, rel)
        import base64
        cof = base64.b64decode(self.pedir("cofre_fechar", {"senha": "senha de teste 1"})[1]["arquivo"])
        # Abrir um cofre para devolver nomes preserva a revisão em andamento.
        self.assertEqual(self.pedir("cofre_abrir", {"senha": "senha de teste 1"}, cof)[0], 200)
        self.assertEqual(self.pedir("gerar")[0], 200)
        self.assertEqual(self.pedir("cofre_abrir", {"senha": "outra senha longa"}, cof)[0], 422)
        self.assertIn("Marina Lopes Tavares", self.pedir("restaurar", {"texto": "[VITIMA_1]"})[1]["texto"])
        # Documento de outro processo começa do zero.
        self.pedir("analisar", {"nome": "b.txt", "perfis": []}, "Compareceu Carla Menezes Prado.".encode())
        self.pedir("gerar")
        self.assertNotIn("Marina", self.pedir("restaurar", {"texto": "[VITIMA_1]"})[1]["texto"])
        self.pedir("limpar")
        self.assertEqual(self.pedir("restaurar", {"texto": "[VITIMA_1]"})[0], 409)

    def test_rede_externa_bloqueada(self):
        codigo = ("import socket\nfrom anonimizador.servidor import bloquear_rede, criar\nbloquear_rede()\ncriar()[0].server_close()\n"
                  "for f in (lambda: socket.create_connection(('1.1.1.1', 443), 2), lambda: socket.create_connection(('example.com', 443), 2),"
                  " lambda: socket.socket().connect_ex(('8.8.8.8', 53))):\n"
                  "    try:\n        f()\n    except OSError as e:\n        print('bloquead' in str(e))\n    else:\n        print(False)\n")
        r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["True"] * 3, r.stderr)
        self.assertTrue(socket)


if __name__ == "__main__":
    unittest.main()
