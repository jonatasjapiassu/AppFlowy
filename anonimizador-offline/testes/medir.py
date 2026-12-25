"""Mede cobertura e excesso no conjunto fictício: python -m testes.medir [conferencia|inedito]"""
import re
from collections import defaultdict

from anonimizador.deteccao import detectar
from anonimizador.motor import Caso
from anonimizador.perfis import CATEGORIAS

from .corpus import DOCUMENTOS

MARCA = re.compile(r"\{\{(\w+)\|([^}]*)\}\}")
NEUTRAS = {"ORGAO", "LOCAL", "EMPRESA"}  # mantidas por padrão: excesso aqui não apaga nada


def ler(fonte):
    texto, ouro, pos = "", [], 0
    for m in MARCA.finditer(fonte):
        texto += fonte[pos:m.start()]
        ouro.append((len(texto), len(texto) + len(m[2]), m[1]))
        texto += m[2]
        pos = m.end()
    return texto + fonte[pos:], ouro


def medir(DOCUMENTOS=DOCUMENTOS):
    total, cobertos, falhas, excessos, achadas = defaultdict(int), defaultdict(int), [], [], 0
    for nome, fonte in DOCUMENTOS.items():
        texto, ouro = ler(fonte)
        spans = [(i, f, e.cat) for e in Caso(texto).entidades for i, f in e.trechos]
        for i, f, cat in ouro:
            total[cat] += 1
            if any(a <= i and f <= b and c == cat for a, b, c in spans):
                cobertos[cat] += 1
            else:
                perto = [(texto[a:b], c) for a, b, c in spans if a < f and i < b]
                falhas.append((nome, cat, texto[i:f], perto))
        for a, b, c in spans:
            if c in NEUTRAS:
                continue
            achadas += 1
            if not any(a < f and i < b for i, f, _ in ouro):
                excessos.append((nome, c, texto[a:b]))
    return total, cobertos, falhas, excessos, achadas


if __name__ == "__main__":
    import sys

    from .corpus_conferencia import DOCUMENTOS as CONFERENCIA
    from .corpus_inedito import DOCUMENTOS as INEDITO

    total, cobertos, falhas, excessos, achadas = medir(CONFERENCIA if "conferencia" in sys.argv else INEDITO if "inedito" in sys.argv else DOCUMENTOS)
    for c in CATEGORIAS:
        if total[c]:
            print(f"{c:16} {cobertos[c]:3}/{total[c]}")
    print(f"\ncobertura {sum(cobertos.values())}/{sum(total.values())}; excessos {len(excessos)} de {achadas}")
    for f in falhas:
        print("FALTOU ", f)
    for e in excessos:
        print("EXCESSO", e)
