"""Correspondência entre marcadores e dados reais, cifrada com senha (Argon2id + AES-256-GCM). Não existe versão sem senha."""
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

CABECALHO = b"COFRE-ANON-1\n"
MINIMO = 12


class CofreError(Exception):
    pass


def _chave(senha, sal):
    return Argon2id(salt=sal, length=32, iterations=3, lanes=4, memory_cost=64 * 1024).derive(senha.encode())


def fechar(mapa, senha):
    if len(senha) < MINIMO:
        raise CofreError(f"Use uma senha de ao menos {MINIMO} caracteres.")
    sal, nonce = os.urandom(16), os.urandom(12)
    corpo = AESGCM(_chave(senha, sal)).encrypt(nonce, json.dumps(mapa, ensure_ascii=False).encode(), CABECALHO)
    return CABECALHO + sal + nonce + corpo


def abrir(dados, senha):
    if not dados.startswith(CABECALHO):
        raise CofreError("Este arquivo não é um cofre do programa.")
    d = dados[len(CABECALHO):]
    try:
        return json.loads(AESGCM(_chave(senha, d[:16])).decrypt(d[16:28], d[28:], CABECALHO))
    except (InvalidTag, ValueError) as e:
        raise CofreError("Senha incorreta ou arquivo alterado.") from e
