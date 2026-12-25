"""Segundo fator TOTP (RFC 6238), compatível com os aplicativos autenticadores comuns."""
import base64
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def novo_segredo():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def codigo(segredo, contador):
    resumo = hmac.new(base64.b32decode(segredo), struct.pack(">Q", contador), "sha1").digest()
    pos = resumo[-1] & 15
    return f"{(struct.unpack('>I', resumo[pos:pos + 4])[0] & 0x7FFFFFFF) % 1000000:06d}"


def conferir(segredo, informado, ultimo, agora=None):
    """Devolve o contador aceito, ou None. `ultimo` impede reusar um código já aceito."""
    atual = int(agora or time.time()) // 30
    informado = (informado or "").replace(" ", "")
    for contador in (atual - 1, atual, atual + 1):
        if contador > ultimo and hmac.compare_digest(codigo(segredo, contador).encode(), informado.encode()):
            return contador
    return None


def uri(segredo, conta, emissor):
    return f"otpauth://totp/{quote(emissor)}:{quote(conta)}?secret={segredo}&issuer={quote(emissor)}"
