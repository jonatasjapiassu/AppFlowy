"""Cifra em repouso (Fernet) e resumos com chave (HMAC)."""
import hashlib
import hmac
import json
from functools import lru_cache

from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.db import models


@lru_cache(maxsize=1)
def _fernet():
    return MultiFernet([Fernet(c.strip().encode()) for c in settings.CHAVES_CIFRA])


def cifrar(dados: bytes) -> str:
    return _fernet().encrypt(dados).decode()


def decifrar(texto: str) -> bytes:
    return _fernet().decrypt(texto.encode())


def hmac_hex(texto: str) -> str:
    return hmac.new(settings.CHAVE_AUDITORIA.encode(), texto.encode(), hashlib.sha256).hexdigest()


class TextoCifrado(models.TextField):
    """TextField gravado cifrado. Não é pesquisável no banco, por desenho."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return value if value in (None, "") else cifrar(value.encode())

    def from_db_value(self, value, expression, connection):
        return value if value in (None, "") else decifrar(value).decode()


class JSONCifrado(models.TextField):
    def get_prep_value(self, value):
        return cifrar(json.dumps(value or {}, ensure_ascii=False).encode())

    def from_db_value(self, value, expression, connection):
        return json.loads(decifrar(value)) if value else {}

    def to_python(self, value):
        return value


class BinarioCifrado(models.TextField):
    def get_prep_value(self, value):
        return cifrar(bytes(value)) if value else ""

    def from_db_value(self, value, expression, connection):
        return decifrar(value) if value else b""

    def to_python(self, value):
        return value
