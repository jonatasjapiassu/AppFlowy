"""Do texto detectado ao texto limpo: entidades, decisões, marcadores, conferência e volta."""
import re
from collections import Counter
from dataclasses import dataclass, field

from . import deteccao
from .deteccao import Achado
from .perfis import CATEGORIAS, cruzar
from .texto import dobrar, so_digitos

PARTICULAS = {"de", "da", "do", "das", "dos", "e"}
NUMERICAS = {"CPF", "CNPJ", "RG", "TELEFONE", "CEP", "MATRICULA", "DOCUMENTO", "PROCESSO"}
MARCADOR = re.compile(r"\[[A-ZÀ-Ú][A-ZÀ-Ú_ ]*\d*\]")


class Impedimento(Exception):
    pass


@dataclass
class Entidade:
    id: int
    cat: str
    chave: str
    formas: Counter = field(default_factory=Counter)
    trechos: list = field(default_factory=list)
    papel: str = ""
    aviso: str = ""
    marcador: str = ""
    decisao: str = ""  # "", "proteger" ou "manter": o que a pessoa escolheu


def partes(nome):
    return tuple(p for p in re.findall(r"[\w'’-]+", dobrar(nome)) if p not in PARTICULAS)


def chave(cat, forma):
    if cat in NUMERICAS and so_digitos(forma):
        return re.sub(r"[^0-9a-z*]", "", dobrar(forma))
    if cat in ("PESSOA", "MENOR"):
        return " ".join(partes(forma))
    return " ".join(dobrar(forma).split())


def _agrupa(menor, maior):
    """O nome curto cabe no longo, na ordem? ("joao silva" em "joao carlos silva")"""
    it = iter(maior)
    return all(p in it for p in menor)


class Caso:
    """Um documento em análise. Vive só na memória; `correspondencia` é o que o cofre guarda."""

    def __init__(self, texto, perfis=(), correspondencia=None):
        self.texto, self.perfis = texto, list(perfis)
        self.anterior = correspondencia or {}  # marcador -> {"cat", "formas"}
        self.manuais, self.entidades = [], []
        self._base = deteccao.detectar(texto)
        self._montar()

    # --- montagem -----------------------------------------------------------------------------

    def _montar(self):
        decisoes = {(e.cat, e.chave): (e.decisao, e.marcador) for e in self.entidades}
        t, dobrado = self.texto, dobrar(self.texto)
        achados = list(self._base)
        for termo, cat in self.manuais:
            achados += [Achado(*m.span(), cat) for m in self._ocorrencias(termo, dobrado)]
        achados = deteccao.unir(achados)
        achados = deteccao.unir(achados + self._propagar(achados, dobrado))
        self.entidades = []
        pessoas = sorted((a for a in achados if a.cat in ("PESSOA", "MENOR")), key=lambda a: -len(partes(t[a.ini:a.fim])))
        for a in pessoas + [a for a in achados if a.cat not in ("PESSOA", "MENOR")]:
            self._acolher(a, t[a.ini:a.fim])
        self.entidades.sort(key=lambda e: min(e.trechos))
        self._papeis()
        for n, e in enumerate(self.entidades):
            e.id = n
            e.trechos.sort()
            e.decisao, e.marcador = decisoes.get((e.cat, e.chave), ("", ""))
        self._numerar()

    @staticmethod
    def _ocorrencias(termo, dobrado):
        corpo = r"\s+".join(re.escape(p) for p in dobrar(termo).split())
        return re.finditer(rf"(?<!\w){corpo}(?!\w)", dobrado) if corpo else ()

    @staticmethod
    def _mesma_coisa(cat, forma, inicial):
        """Instituição e lugar só valem com a inicial maiúscula: "Reitoria" não é "reitoria" em sentido comum."""
        return cat not in ("ORGAO", "LOCAL", "EMPRESA") or not forma[0].isupper() or inicial.isupper()

    def _propagar(self, achados, dobrado):
        """Achado uma vez, vale no documento inteiro: nome completo e cada parte marcante dele."""
        t, novos = self.texto, []
        conhecidas = {p for a in achados if a.cat in ("PESSOA", "MENOR") for p in partes(t[a.ini:a.fim])}
        # Sobrenome sozinho que o modelo tomou por lugar ("Pereira") não bloqueia a propagação.
        ocupados = [(a.ini, a.fim) for a in achados if a.cat in ("PESSOA", "MENOR", "EMPRESA", "ENDERECO")
                    or a.cat in ("ORGAO", "LOCAL") and not conhecidas.issuperset(partes(t[a.ini:a.fim]))]
        inteiros, soltos = {}, {}
        for a in achados:
            if a.cat not in ("PESSOA", "MENOR"):
                if a.cat not in ("DATA", "HORARIO", "IDADE", "VALOR"):
                    inteiros.setdefault(" ".join(t[a.ini:a.fim].split()), a.cat)
                continue
            inteiros.setdefault(" ".join(t[a.ini:a.fim].split()), a.cat)
            nomes = partes(t[a.ini:a.fim])
            if len(nomes) > 1:  # nome.sobrenome em login ou caminho de arquivo
                novos += [Achado(*m.span(), a.cat) for m in re.finditer(rf"(?<!\w){re.escape(nomes[0])}[._]{re.escape(nomes[-1])}(?![\w@])", dobrado)]
            for p in nomes:
                if len(p) >= 4 and p not in deteccao.NAO_NOME and (len(nomes) > 1 or p in deteccao.PRENOMES):
                    soltos.setdefault(p, a.cat)
        # A correspondência de outro documento do mesmo processo também serve de pista.
        for d in self.anterior.values():
            for f in d["formas"]:
                inteiros.setdefault(f, d["cat"])
        for forma, cat in inteiros.items():
            novos += [Achado(*m.span(), cat) for m in self._ocorrencias(forma, dobrado) if self._mesma_coisa(cat, forma, t[m.start()])]
        for p, cat in soltos.items():
            for m in self._ocorrencias(p, dobrado):
                if t[m.start()].isupper() and not any(i <= m.start() and m.end() <= f for i, f in ocupados):
                    novos.append(Achado(*m.span(), cat))
        return novos

    def _acolher(self, a, forma):
        k = chave(a.cat, forma)
        alvo = next((e for e in self.entidades if e.cat == a.cat and e.chave == k), None)
        if not alvo and a.cat in ("PESSOA", "MENOR"):
            p = tuple(k.split())
            candidatos = [e for e in self.entidades if e.cat in ("PESSOA", "MENOR") and _agrupa(p, e.chave.split())]
            if len(candidatos) == 1:
                alvo = candidatos[0]
            elif candidatos:
                alvo = Entidade(0, a.cat, k, aviso="Pode ser mais de uma pessoa: " + " ou ".join(e.formas.most_common(1)[0][0] for e in candidatos) + ".")
                self.entidades.append(alvo)
        if not alvo:
            alvo = Entidade(0, a.cat, k)
            self.entidades.append(alvo)
        if a.cat == "MENOR":
            alvo.cat = "MENOR"
        alvo.formas[" ".join(forma.split())] += 1
        alvo.trechos.append((a.ini, a.fim))

    def _papeis(self):
        for e in self.entidades:
            if e.cat not in ("PESSOA", "MENOR"):
                continue
            vistos = {p for i, f in e.trechos if (p := deteccao.papel_no_contexto(self.texto, i, f))}
            if "MENOR" in vistos:
                e.cat = "MENOR"
            vistos.discard("MENOR")
            fortes = vistos & {"VITIMA", "DENUNCIANTE", "INVESTIGADO", "TESTEMUNHA"} or vistos
            if len(fortes) == 1:
                e.papel = fortes.pop()
            elif {"VITIMA", "DENUNCIANTE"} == fortes:
                e.papel = "VITIMA"
            elif fortes:
                # Papel trocado inverteria o sentido do caso: na dúvida, marcador neutro.
                e.aviso = (e.aviso + " Papéis diferentes no texto: confira o marcador.").strip()

    def _numerar(self):
        # Marcador que já exista no original não pode ser reutilizado.
        usados = set(MARCADOR.findall(self.texto)) | set(self.anterior) | {e.marcador for e in self.entidades if e.marcador}
        for e in self.entidades:
            if e.marcador:
                continue
            for m, d in self.anterior.items():
                formas = {chave(e.cat, f) for f in d["formas"]}
                if d["cat"] == e.cat and e.chave in formas:
                    e.marcador = m
                    break
            else:
                base = CATEGORIAS[e.cat][1]
                if e.cat == "PESSOA" and e.papel:
                    base = e.papel
                n = 1
                while f"[{base}_{n}]" in usados:
                    n += 1
                e.marcador = f"[{base}_{n}]"
                usados.add(e.marcador)

    # --- decisões -----------------------------------------------------------------------------

    @property
    def regras(self):
        return cruzar(self.perfis)

    def acao(self, e):
        """O que acontece com a entidade: proteger, manter ou decidir."""
        regra = self.regras[e.cat][0]
        if e.decisao:
            return e.decisao
        return {"travar": "proteger", "proteger": "proteger", "alertar": "decidir"}.get(regra, "manter")

    def decidir(self, id_, decisao=None, marcador=None, confirmo=False):
        e = self.entidades[id_]
        if decisao is not None:
            if decisao not in ("", "proteger", "manter"):
                raise Impedimento("Decisão desconhecida.")
            # Trava não impede corrigir falso positivo, mas exige confirmação expressa.
            if decisao == "manter" and self.regras[e.cat][0] == "travar" and not confirmo:
                raise Impedimento("TRAVA")
            e.decisao = decisao
        if marcador is not None:
            m = "[" + marcador.strip().strip("[]").upper() + "]"
            if not MARCADOR.fullmatch(m):
                raise Impedimento("Use letras, sublinhado e número no fim, por exemplo VITIMA_1.")
            if m in MARCADOR.findall(self.texto):
                raise Impedimento("Esse marcador já aparece no texto original.")
            # Repetir o marcador de outra pessoa une as duas: é assim que se corrige apelido e grafia.
            if any(o is not e and o.marcador == m and (o.cat == "PESSOA" or o.cat == "MENOR") != (e.cat in ("PESSOA", "MENOR")) for o in self.entidades):
                raise Impedimento("Esse marcador já é de outro tipo de dado.")
            e.marcador = m

    def incluir(self, termo, cat):
        termo = " ".join(termo.split())
        if cat not in CATEGORIAS or len(termo) < 2:
            raise Impedimento("Selecione ao menos dois caracteres e um tipo.")
        if not any(True for _ in self._ocorrencias(termo, dobrar(self.texto))):
            raise Impedimento("Selecione a palavra inteira.")
        self.manuais.append((termo, cat))
        self._montar()
        for e in self.entidades:
            if e.cat == cat and e.chave == chave(cat, termo):
                e.decisao = "proteger"

    def trocar_perfis(self, perfis):
        self.perfis = list(perfis)

    # --- saída ----------------------------------------------------------------------------------

    def gerar(self):
        """Texto limpo. Recusa se faltar decisão ou se a conferência achar dado protegido à mostra."""
        pendentes = [e for e in self.entidades if self.acao(e) == "decidir"]
        if pendentes:
            raise Impedimento(f"Falta decidir sobre {len(pendentes)} item(ns) em alerta.")
        cortes = sorted((i, f, e.marcador) for e in self.entidades if self.acao(e) == "proteger" for i, f in e.trechos)
        saida, pos = [], 0
        for i, f, m in cortes:
            saida += [self.texto[pos:i], m]
            pos = f
        limpo = "".join(saida) + self.texto[pos:]
        self._conferir(limpo)
        return limpo

    def _conferir(self, limpo):
        """Segunda leitura, independente dos cortes: procura cada valor protegido e identificadores novos."""
        sem_marcador = MARCADOR.sub(" ☐☐☐☐☐☐ ", limpo)  # largo o bastante para não emendar rótulo com número alheio
        dobrado, digitos = dobrar(sem_marcador), so_digitos(re.sub(r"(?<=\d)[ .\-/](?=\d)", "", sem_marcador))
        sobras = []
        mantidas = {f for e in self.entidades if self.acao(e) == "manter" for f in e.formas}
        for e in self.entidades:
            if self.acao(e) != "proteger" or e.cat in ("IDADE", "HORARIO", "VALOR"):
                continue
            for forma in e.formas:
                if forma in mantidas:
                    continue
                if any(self._mesma_coisa(e.cat, forma, sem_marcador[m.start()]) for m in self._ocorrencias(forma, dobrado)):
                    # Nome solto em minúscula ou dentro de instituição pode ser palavra comum.
                    if e.cat in ("PESSOA", "MENOR") and len(partes(forma)) == 1:
                        continue
                    sobras.append(e)
                    break
                d = so_digitos(forma)
                if e.cat in ("CPF", "TELEFONE", "RG") and len(d) >= 8 and d in digitos:
                    sobras.append(e)
                    break
        liberados = {chave(e.cat, f) for e in self.entidades if self.acao(e) == "manter" for f in e.formas}
        for a in deteccao.identificadores(sem_marcador):
            if not any(ch.isalnum() for ch in sem_marcador[a.ini:a.fim]):
                continue
            if a.cat in ("CPF", "EMAIL", "CREDENCIAL", "TELEFONE", "IP", "CONTA", "RG") and self.regras[a.cat][0] in ("travar", "proteger") and chave(a.cat, sem_marcador[a.ini:a.fim]) not in liberados:
                raise Impedimento(f"A conferência final achou {CATEGORIAS[a.cat][0]} à mostra, perto de “{' '.join(sem_marcador[max(0, a.ini - 40):a.fim].split())}”. Nada foi gerado: marque o trecho e tente de novo.")
        if sobras:
            nomes = ", ".join(sorted({s.marcador for s in sobras}))
            raise Impedimento(f"A conferência final ainda achou no texto o conteúdo de {nomes}. Nada foi gerado: revise esses itens.")

    @property
    def correspondencia(self):
        mapa = {m: {"cat": d["cat"], "formas": list(d["formas"])} for m, d in self.anterior.items()}
        for e in self.entidades:
            if self.acao(e) == "proteger":
                d = mapa.setdefault(e.marcador, {"cat": e.cat, "formas": []})
                # A forma mais completa vem primeiro: é ela que volta ao restaurar.
                d["formas"] = sorted({*d["formas"], *e.formas}, key=lambda f: (-len(partes(f)), -len(f), f))
        return mapa

    def risco(self):
        """Pistas indiretas que, juntas, podem apontar quem é a pessoa mesmo sem o nome."""
        mantidas = Counter()
        for e in self.entidades:
            if self.acao(e) == "manter" and e.cat in ("LOCAL", "ORGAO", "IDADE", "DATA", "HORARIO", "PROCESSO"):
                mantidas[e.cat] += 1
        cargos = len(re.findall(r"\b(?:diretor|coordenador|chefe|reitor|pr[óo]-reitor|[úu]nic[oa] )[a-z]*", self.texto, re.I))
        pistas = [CATEGORIAS[c][0] for c in ("LOCAL", "IDADE", "PROCESSO", "HORARIO") if mantidas[c]]
        if cargos:
            pistas.append("Cargo de chefia ou função única")
        nivel = "alto" if len(pistas) >= 3 else "médio" if len(pistas) == 2 else "baixo"
        return {"nivel": nivel, "pistas": pistas}


def restaurar(texto, mapa):
    """Devolve (texto com os dados de volta, marcadores que não existem na correspondência)."""
    estranhos = set()

    def troca(m):
        d = mapa.get(m.group())
        if d:
            return d["formas"][0]
        estranhos.add(m.group())
        return m.group()

    # A IA às vezes devolve o marcador com barra de markdown ou em negrito por dentro.
    texto = re.sub(r"\\([\[\]_])", r"\1", texto)
    return MARCADOR.sub(troca, texto), sorted(estranhos)
