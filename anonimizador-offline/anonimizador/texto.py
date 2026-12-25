import unicodedata


def dobrar(s):
    """Minúsculas sem acento, com o mesmo comprimento: as posições continuam valendo no original."""
    saida = []
    for c in s:
        b = unicodedata.normalize("NFD", c)[0].lower()
        saida.append(b if len(b) == 1 else c)
    return "".join(saida)


def so_digitos(s):
    return "".join(c for c in s if c.isdigit())
