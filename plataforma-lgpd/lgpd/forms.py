import re

from django import forms
from django.conf import settings
from django.utils import timezone

from . import regras
from .minutas import ELETIVO
from .models import Diligencia, Incidente, Operacao, Solicitacao, TokenAPI, Usuario

VAZIO = [("", ELETIVO)]


class CampoData(forms.DateInput):
    input_type = "date"

    def __init__(self, **k):
        super().__init__(format="%Y-%m-%d", **k)


class CampoDataHora(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **k):
        super().__init__(format="%Y-%m-%dT%H:%M", **k)


def cpf_valido(cpf):
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(cpf[i]) * (n + 1 - i) for i in range(n))
        if int(cpf[n]) != soma * 10 % 11 % 10:
            return False
    return True


class SolicitacaoForm(forms.ModelForm):
    formato = forms.ChoiceField(
        label="Como prefere receber", choices=[("ELETRONICO", "Por meio eletrônico, neste portal"), ("IMPRESSO", "Impresso")]
    )
    vinculo = forms.ChoiceField(
        label="Seu vínculo com a instituição", required=False, choices=VAZIO + [(t, t) for t in regras.TITULARES]
    )
    por_representante = forms.BooleanField(label="Estou pedindo em nome de outra pessoa, como representante legal", required=False)
    ciencia = forms.BooleanField(label="Li como meus dados serão usados para atender a este pedido")
    # Armadilha para robôs: fica fora da tela, e pessoa nenhuma preenche.
    site = forms.CharField(required=False, label="Deixe em branco", widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = Solicitacao
        fields = ["direito", "nome", "cpf", "email", "vinculo", "por_representante", "representante", "descricao", "formato"]
        widgets = {
            "nome": forms.TextInput(attrs={"autocomplete": "name"}),
            "cpf": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "representante": forms.Textarea(attrs={"rows": 2}),
            "descricao": forms.Textarea(attrs={"rows": 5}),
        }
        help_texts = {
            "descricao": "Conte o que precisa, com período, campus ou sistema, se souber. Não inclua dados de saúde nem de outras pessoas.",
            "cpf": "Usado só para localizar seus registros. Fica cifrado.",
            "representante": "Informe o seu nome e o instrumento, por exemplo procuração ou guarda. Não é preciso anexar agora.",
        }

    def clean_cpf(self):
        cpf = re.sub(r"\D", "", self.cleaned_data["cpf"])
        if not cpf_valido(cpf):
            raise forms.ValidationError("CPF inválido.")
        return cpf

    def clean_email(self):
        return forms.EmailField().clean(self.cleaned_data["email"])

    def clean_nome(self):
        nome = " ".join(self.cleaned_data["nome"].split())
        if not 5 <= len(nome) <= 200:
            raise forms.ValidationError("Informe o nome completo.")
        return nome

    def clean_descricao(self):
        if len(self.cleaned_data["descricao"]) > 5000:
            raise forms.ValidationError("Resuma em até 5.000 caracteres.")
        return self.cleaned_data["descricao"]

    def clean(self):
        d = super().clean()
        if d.get("site"):
            raise forms.ValidationError("Não foi possível registrar o pedido.")
        if d.get("por_representante") and not d.get("representante"):
            self.add_error("representante", "Informe quem representa e com qual instrumento (LGPD, art. 18, § 3º).")
        if not d.get("por_representante"):
            d["representante"] = ""
        return d


class AcompanharForm(forms.Form):
    protocolo = forms.CharField(max_length=20)
    codigo = forms.CharField(label="Código de acesso", max_length=64, widget=forms.PasswordInput(attrs={"autocomplete": "off"}))


def _multipla(rotulo, opcoes):
    return forms.MultipleChoiceField(
        label=rotulo, required=False, choices=[(o, o) for o in opcoes], widget=forms.CheckboxSelectMultiple
    )


def _escolha(rotulo, opcoes):
    return forms.ChoiceField(label=rotulo, required=False, choices=VAZIO + list(opcoes.items()))


class OperacaoForm(forms.ModelForm):
    categorias_titulares = _multipla("Categorias de titulares", regras.TITULARES)
    dados_sensiveis = _multipla("Dados sensíveis tratados (LGPD, art. 5º, II)", regras.SENSIVEIS)
    medidas_seguranca = _multipla("Medidas de segurança", regras.MEDIDAS)
    base_art7 = _escolha("Hipótese legal (LGPD, art. 7º)", regras.ART7)
    base_art11 = _escolha("Hipótese legal para dados sensíveis (LGPD, art. 11)", regras.ART11)
    hipotese_art26 = _escolha("Hipótese de transferência a ente privado (LGPD, art. 26, § 1º)", regras.ART26)
    hipotese_art33 = _escolha("Hipótese de transferência internacional (LGPD, art. 33)", regras.ART33)
    destinacao = _escolha("Destinação ao fim do tratamento", regras.DESTINACAO)

    class Meta:
        model = Operacao
        exclude = ["codigo", "status", "criado_por", "devolucao"]
        labels = {"unidade": "Unidade responsável"}

    def __init__(self, *a, usuario, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            if isinstance(f.widget, forms.Textarea):
                f.widget.attrs["rows"] = 3
        if not usuario.encarregado:
            self.fields["unidade"].queryset = self.fields["unidade"].queryset.filter(pk=usuario.unidade_id)


class IncidenteForm(forms.ModelForm):
    criterios = _multipla("Critérios de risco presentes (Resolução CD/ANPD 15/2024, Anexo, art. 5º)", regras.CRITERIOS_INCIDENTE)

    class Meta:
        model = Incidente
        exclude = ["criado_por", "encerrado_em"]
        widgets = {c: CampoDataHora() for c in ("ocorrido_em", "ciencia_em", "comunicado_anpd_em", "comunicado_titulares_em")}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            if isinstance(f.widget, forms.Textarea):
                f.widget.attrs["rows"] = 3

    def clean(self):
        d, agora = super().clean(), timezone.now()
        for c in ("ocorrido_em", "ciencia_em", "comunicado_anpd_em", "comunicado_titulares_em"):
            if d.get(c) and d[c] > agora:
                self.add_error(c, "A data não pode estar no futuro.")
        if d.get("ocorrido_em") and d.get("ciencia_em") and d["ciencia_em"] < d["ocorrido_em"]:
            self.add_error("ciencia_em", "A ciência não pode ser anterior à ocorrência.")
        return d


class DiligenciaForm(forms.ModelForm):
    class Meta:
        model = Diligencia
        fields = ["unidade", "pergunta", "prazo"]
        widgets = {"prazo": CampoData(), "pergunta": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *a, solicitacao, **k):
        self.solicitacao = solicitacao
        super().__init__(*a, **k)

    def clean_prazo(self):
        p = self.cleaned_data["prazo"]
        if not timezone.localdate() <= p <= max(self.solicitacao.prazo, timezone.localdate()):
            raise forms.ValidationError(f"Use uma data entre hoje e o prazo do titular ({self.solicitacao.prazo:%d/%m/%Y}).")
        return p


class RespostaDiligenciaForm(forms.ModelForm):
    class Meta:
        model = Diligencia
        fields = ["localizou", "sistemas", "resposta"]
        widgets = {"resposta": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            f.required = True


class DocumentoForm(forms.Form):
    """Monta a página a partir dos campos do modelo. Rascunho aceita campo vazio; a assinatura não."""

    def __init__(self, *a, modelo, **k):
        super().__init__(*a, **k)
        for c in modelo.campos:
            comum = {"label": c.rotulo + ("" if c.obrigatorio else " (opcional)"), "required": False, "help_text": c.ajuda}
            attrs = {"data-quando": "=".join(c.quando)} if c.quando else {}
            if c.tipo == "escolha":
                f = forms.ChoiceField(choices=VAZIO + list(c.opcoes), widget=forms.Select(attrs=attrs), **comum)
            elif c.tipo == "data":
                f = forms.DateField(widget=CampoData(attrs=attrs), **comum)
            elif c.tipo == "texto":
                f = forms.CharField(max_length=300, widget=forms.TextInput(attrs=attrs), **comum)
            else:
                f = forms.CharField(max_length=20000, widget=forms.Textarea(attrs=attrs | {"rows": 4}), **comum)
            self.fields[c.nome] = f

    def dados(self):
        return {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in self.cleaned_data.items()}


class VinculoSuapForm(forms.Form):
    suap_numero = forms.CharField(label="Número do documento no SUAP", max_length=80)
    suap_verificador = forms.CharField(label="Código verificador", max_length=80)
    arquivo = forms.FileField(label="PDF assinado no SUAP (opcional)", required=False)

    def clean_arquivo(self):
        arq = self.cleaned_data["arquivo"]
        if not arq:
            return b""
        if arq.size > settings.PDF_EXTERNO_MAX:
            raise forms.ValidationError("O arquivo passa de 10 MB.")
        conteudo = arq.read()
        if not conteudo.startswith(b"%PDF-"):
            raise forms.ValidationError("Envie um arquivo PDF.")
        return conteudo


class UsuarioForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["username", "nome", "email", "cargo", "unidade", "papel", "is_active"]
        labels = {"username": "Matrícula (a mesma do SUAP)", "nome": "Nome completo", "is_active": "Conta ativa"}
        help_texts = {"username": "", "is_active": ""}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["nome"].required = True


class TokenForm(forms.ModelForm):
    escopos = forms.MultipleChoiceField(label="Permissões", choices=TokenAPI.ESCOPOS, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = TokenAPI
        fields = ["nome", "escopos", "expira_em"]
        widgets = {"expira_em": CampoData()}
