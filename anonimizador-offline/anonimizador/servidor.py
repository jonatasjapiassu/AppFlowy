"""Tela local. Atende só este computador, com chave de sessão, e o processo fica impedido de abrir conexão externa."""
import base64
import hashlib
import ipaddress
import json
import secrets
import socket
import threading
from collections import Counter
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from . import cofre, saida
from .leitura import LIMITE, LeituraError, ler, tem_ocr
from .motor import Caso, Impedimento, restaurar
from .perfis import CATEGORIAS, PERFIS, sugerir

TELA = Path(__file__).parent / "tela"
ESTATICOS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/estilo.css": ("estilo.css", "text/css")}


class RedeBloqueada(OSError):
    pass


def bloquear_rede():
    """Nenhuma biblioteca deste processo consegue falar com outro computador, nem por engano."""
    original = socket.socket.connect

    def conectar(self, endereco):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            try:
                local = ipaddress.ip_address(endereco[0]).is_loopback
            except ValueError:
                local = endereco[0] == "localhost"
            if not local:
                raise RedeBloqueada("Conexão externa bloqueada: o programa trabalha só neste computador.")
        return original(self, endereco)

    def resolver(nome, *a, **k):
        if nome not in (None, "", "localhost", "127.0.0.1", "::1"):
            raise RedeBloqueada("Consulta externa bloqueada.")
        return _getaddrinfo(nome, *a, **k)

    _getaddrinfo = socket.getaddrinfo
    socket.socket.connect, socket.getaddrinfo = conectar, resolver
    socket.socket.connect_ex = lambda self, e: conectar(self, e) or 0


class Sessao:
    def __init__(self):
        self.trava = threading.Lock()
        self.esquecer()

    def esquecer(self):
        self.caso, self.correspondencia, self.volta, self.origem, self.avisos, self.sugeridos = None, {}, None, "", [], []

    def _exigir(self):
        if not self.caso:
            raise Impedimento("Abra um documento primeiro.")
        return self.caso

    def estado(self):
        c = self._exigir()
        regras = c.regras
        return {
            "texto": c.texto, "perfis": c.perfis, "avisos": self.avisos, "sugeridos": self.sugeridos, "risco": c.risco(),
            "regras": {k: {"acao": a, "por": por} for k, (a, por) in regras.items()},
            "entidades": [{
                "id": e.id, "cat": e.cat, "rotulo": CATEGORIAS[e.cat][0], "formas": [f for f, _ in e.formas.most_common()],
                "trechos": e.trechos, "acao": c.acao(e), "decisao": e.decisao, "marcador": e.marcador, "aviso": e.aviso,
                "regra": regras[e.cat][0],
            } for e in c.entidades],
        }

    # --- comandos chamados pela tela ---

    def analisar(self, d, corpo):
        texto, avisos = ler(d["nome"], corpo)
        if not d.get("continuar"):
            self.correspondencia = {}  # processos sem relação não se misturam no mesmo cofre
        self.caso = Caso(texto, d["perfis"], self.correspondencia)
        self.origem, self.avisos = hashlib.sha256(corpo).hexdigest(), avisos
        self.sugeridos = sugerir(texto, Counter(e.cat for e in self.caso.entidades))
        return self.estado()

    def perfis(self, d, _):
        self._exigir().trocar_perfis([p for p in d["perfis"] if p in PERFIS])
        return self.estado()

    def decidir(self, d, _):
        c = self._exigir()
        for i in d["ids"]:
            c.decidir(i, d.get("decisao"), d.get("marcador"), bool(d.get("confirmo")))
        return self.estado()

    def incluir(self, d, _):
        self._exigir().incluir(d["termo"], d["cat"])
        return self.estado()

    def gerar(self, d, _):
        c = self._exigir()
        limpo = c.gerar()
        contagem = Counter(CATEGORIAS[e.cat][0] for e in c.entidades if c.acao(e) == "proteger")
        mantidos = Counter(CATEGORIAS[e.cat][0] for e in c.entidades if c.acao(e) == "manter")
        liberados = Counter(CATEGORIAS[e.cat][0] for e in c.entidades if e.decisao == "manter" and c.regras[e.cat][0] in ("travar", "proteger"))
        # O relatório comprova o tratamento sem levar nenhum dado do documento.
        relatorio = {
            "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"), "sha256_original": self.origem,
            "sha256_texto_limpo": hashlib.sha256(limpo.encode()).hexdigest(), "perfis": [PERFIS[p].nome for p in c.perfis],
            "protegidos": contagem, "mantidos": mantidos, "liberados_pela_revisao": liberados,
            "risco_de_reidentificacao": c.risco(), "avisos_da_leitura": self.avisos,
        }
        self.correspondencia, self.volta = c.correspondencia, None
        return {"limpo": limpo, "relatorio": relatorio}

    def baixar(self, d, _):
        if d["formato"] not in saida.FORMATOS:
            raise Impedimento("Formato desconhecido.")
        return {"arquivo": base64.b64encode(saida.FORMATOS[d["formato"]](self._exigir().gerar())).decode()}

    def cofre_fechar(self, d, _):
        if self.caso:
            self.caso.gerar()
            self.correspondencia = self.caso.correspondencia
        if not self.correspondencia:
            raise Impedimento("Ainda não há marcadores para guardar.")
        return {"arquivo": base64.b64encode(cofre.fechar(self.correspondencia, d["senha"])).decode()}

    def cofre_abrir(self, d, corpo):
        mapa = cofre.abrir(corpo, d["senha"])
        if d.get("continuar"):
            self.correspondencia, self.caso = mapa, None
        else:
            self.volta = mapa  # só para devolver nomes: não mexe na revisão em andamento
        return {"marcadores": len(mapa)}

    def restaurar(self, d, _):
        mapa = self.volta or self.correspondencia
        if not mapa:
            raise Impedimento("Gere o texto limpo ou abra um cofre primeiro.")
        texto, estranhos = restaurar(d["texto"], mapa)
        return {"texto": texto, "estranhos": estranhos}

    def limpar(self, d, _):
        self.esquecer()
        return {}

    COMANDOS = {"analisar", "perfis", "decidir", "incluir", "gerar", "baixar", "cofre_fechar", "cofre_abrir", "restaurar", "limpar"}


def criar(porta=0):
    chave, sessao = secrets.token_urlsafe(32), Sessao()

    class Pedido(BaseHTTPRequestHandler):
        server_version, sys_version = "Local", ""

        def log_message(self, *a):
            pass  # nada do documento vai para o terminal

        def _enviar(self, status, tipo, corpo):
            self.send_response(status)
            self.send_header("Content-Type", f"{tipo}; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                                                        "form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(corpo)

        def _json(self, status, dados):
            self._enviar(status, "application/json", json.dumps(dados, ensure_ascii=False).encode())

        def _hospedeiro_ok(self):
            # Impede que um site aberto no navegador alcance o programa por um nome que aponte para cá.
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self._hospedeiro_ok() or self.path not in ESTATICOS:
                return self._enviar(404, "text/plain", b"")
            nome, tipo = ESTATICOS[self.path]
            self._enviar(200, tipo, (TELA / nome).read_bytes())

        def do_POST(self):
            if not self._hospedeiro_ok() or not secrets.compare_digest(self.headers.get("X-Chave", "").encode(), chave.encode()):
                self.close_connection = True
                return self._json(403, {"erro": "Sessão inválida. Feche a aba e abra o programa de novo."})
            tamanho = int(self.headers.get("Content-Length") or 0)
            if tamanho > LIMITE:
                self.close_connection = True
                return self._json(413, {"erro": "O arquivo passa de 60 MB. Divida-o em partes."})
            corpo, comando = self.rfile.read(tamanho), self.path.removeprefix("/api/")
            try:
                if comando == "catalogo":
                    return self._json(200, {
                        "categorias": {k: v[0] for k, v in CATEGORIAS.items()}, "ocr": tem_ocr(),
                        "perfis": {k: {"nome": p.nome, "grupo": p.grupo, "descricao": p.descricao} for k, p in PERFIS.items()}})
                if comando not in Sessao.COMANDOS:
                    return self._json(404, {"erro": "Comando desconhecido."})
                if cab := self.headers.get("X-Dados"):
                    dados = json.loads(unquote(cab))
                else:
                    dados, corpo = json.loads(corpo or b"{}"), b""
                with sessao.trava:
                    self._json(200, getattr(sessao, comando)(dados, corpo))
            except Impedimento as e:
                self._json(409, {"erro": str(e)})
            except (LeituraError, cofre.CofreError) as e:
                self._json(422, {"erro": str(e)})
            except (KeyError, ValueError, TypeError, IndexError):
                self._json(400, {"erro": "Pedido inválido."})

    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    servidor.daemon_threads = True
    return servidor, chave
