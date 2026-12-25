"""Campo de seleção múltipla com espaço para o que não está na lista. Grava um texto só, com as escolhas separadas por ponto e vírgula."""
from django import forms

SEPARADOR = "; "


def _separar(texto):
    return [p.strip() for p in (texto or "").split(";") if p.strip()]


class SelecaoComOutroWidget(forms.MultiWidget):
    def __init__(self, opcoes=(), attrs=None):
        super().__init__([forms.CheckboxSelectMultiple(choices=[(o, o) for o in opcoes]), forms.TextInput(attrs={"placeholder": "Outro (opcional)", "aria-label": "Outro"})], attrs)

    def decompress(self, valor):
        conhecidas = {v for v, _ in self.widgets[0].choices}
        partes = _separar(valor)
        return [[p for p in partes if p in conhecidas], SEPARADOR.join(p for p in partes if p not in conhecidas)]


class SelecaoComOutro(forms.MultiValueField):
    """`opcoes` pode ser uma lista ou uma função, consultada a cada formulário."""

    grupo = True

    def __init__(self, *, opcoes, attrs=None, **k):
        self.fonte = opcoes if callable(opcoes) else None  # só consulta o banco quando o formulário é aberto
        opcoes = [] if self.fonte else opcoes
        k["require_all_fields"] = False
        super().__init__(
            [forms.MultipleChoiceField(choices=[(o, o) for o in opcoes], required=False), forms.CharField(max_length=2000, required=False)],
            widget=SelecaoComOutroWidget(opcoes, attrs), **k)

    def __deepcopy__(self, memo):
        campo = super().__deepcopy__(memo)
        if self.fonte:
            opcoes = [(o, o) for o in self.fonte()]
            campo.fields[0].choices = opcoes
            campo.widget.widgets[0].choices = opcoes
        return campo

    def compress(self, valores):
        if not valores:
            return ""
        marcadas, outro = valores
        return SEPARADOR.join([*(marcadas or []), *_separar(outro)])
