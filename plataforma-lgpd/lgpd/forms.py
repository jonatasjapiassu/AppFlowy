import re

from django import forms
from django.conf import settings
from django.utils import timezone

from . import listas, prazos, regras
from .campos import SelecaoComOutro
from .minutas import ELETIVO
from .models import Consulta, Diligencia, Incidente, Operacao, Sistema, Solicitacao, TokenAPI, Unidade, Usuario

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


PISTAS = ["campus", "atividade", "curso_setor", "periodo", "matricula", "onde_achar", "outros_nomes", "nome_mae", "telefone"]


class SolicitacaoForm(forms.ModelForm):
    atividade = SelecaoComOutro(label="O que você fez na instituição", opcoes=listas.VINCULO_ATIVIDADE, required=False)
    onde_achar = SelecaoComOutro(label="Onde acredita que os dados estão", opcoes=listas.ONDE_ACHAR, required=False)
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
        fields = ["direito", "nome", "cpf", "email", "vinculo", "por_representante", "representante", "descricao", "formato", *PISTAS]
        widgets = {
            "nome": forms.TextInput(attrs={"autocomplete": "name"}),
            "cpf": forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "representante": forms.Textarea(attrs={"rows": 2}),
            "descricao": forms.Textarea(attrs={"rows": 5}),
            "curso_setor": forms.TextInput(), "matricula": forms.TextInput(), "outros_nomes": forms.TextInput(), "nome_mae": forms.TextInput(),
            "periodo": forms.TextInput(attrs={"placeholder": "Ex.: 2015 a 2018"}), "telefone": forms.TextInput(attrs={"inputmode": "tel"}),
        }
        help_texts = {
            "descricao": "Conte o que precisa. Não inclua dados de saúde nem de outras pessoas.",
            "cpf": "Usado só para localizar seus registros. Fica cifrado.",
            "outros_nomes": "Nome de solteiro, nome anterior ou nome social.",
            "nome_mae": "Ajuda a distinguir pessoas com o mesmo nome e a achar registros antigos.",
            "representante": "Informe o seu nome e o instrumento, por exemplo procuração ou guarda. Não é preciso anexar agora.",
        }

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["campus"].queryset = Unidade.objects.filter(campus=True)
        self.fields["campus"].label_from_instance = lambda u: u.nome
        self.fields["campus"].empty_label = "Não sei ou prefiro não informar"

    def pistas(self):
        return [self[n] for n in PISTAS]

    def principais(self):
        return [self[n] for n in ("direito", "nome", "cpf", "email", "vinculo", "por_representante", "representante", "descricao")]

    def finais(self):
        return [self[n] for n in ("formato", "ciencia", "site")]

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
        for n in PISTAS:
            if n != "campus" and len(d.get(n) or "") > 500:
                self.add_error(n, "Resuma em até 500 caracteres.")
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
    sistema = SelecaoComOutro(label="Sistemas e arquivos usados", opcoes=Sistema.nomes, required=False)
    dados_comuns = SelecaoComOutro(label="Dados pessoais tratados", opcoes=listas.CATEGORIAS_DADOS, required=False)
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
    natureza_dados = SelecaoComOutro(label="Natureza e categoria dos dados pessoais afetados", opcoes=listas.CATEGORIAS_DADOS, required=False)
    criterios = _multipla("Critérios de risco presentes (Resolução CD/ANPD 15/2024, Anexo, art. 5º)", regras.CRITERIOS_INCIDENTE)

    class Meta:
        model = Incidente
        exclude = ["criado_por", "encerrado_em"]
        widgets = {c: CampoDataHora() for c in ("ocorrido_em", "ciencia_em", "comunicado_anpd_em", "comunicado_titulares_em",
                                               "declaracao_anpd_em", "complemento_anpd_em")}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            if isinstance(f.widget, forms.Textarea):
                f.widget.attrs["rows"] = 3

    def clean(self):
        d, agora = super().clean(), timezone.now()
        for c in ("ocorrido_em", "ciencia_em", "comunicado_anpd_em", "comunicado_titulares_em", "declaracao_anpd_em", "complemento_anpd_em"):
            if d.get(c) and d[c] > agora:
                self.add_error(c, "A data não pode estar no futuro.")
        if d.get("ocorrido_em") and d.get("ciencia_em") and d["ciencia_em"] < d["ocorrido_em"]:
            self.add_error("ciencia_em", "A ciência não pode ser anterior à ocorrência.")
        return d


class DiligenciaForm(forms.Form):
    """Distribui a demanda a uma ou mais unidades de uma vez."""

    unidades = forms.ModelMultipleChoiceField(label="Unidades que vão receber a demanda", queryset=Unidade.objects.all(), widget=forms.CheckboxSelectMultiple)
    providencia = forms.ChoiceField(label="O que a unidade deve fazer", choices=listas.PROVIDENCIAS.items())
    dados_busca = forms.MultipleChoiceField(label="Dados que a unidade verá, além do nome", required=False, widget=forms.CheckboxSelectMultiple)
    pergunta = forms.CharField(label="Detalhes para a unidade (opcional)", required=False, max_length=5000, widget=forms.Textarea(attrs={"rows": 3}))
    prazo = forms.DateField(label="Prazo para resposta", widget=CampoData())

    def __init__(self, *a, solicitacao, **k):
        s = self.solicitacao = solicitacao
        super().__init__(*a, **k)
        com_ponto_focal = set(Usuario.objects.filter(papel=Usuario.Papel.PONTO_FOCAL, is_active=True).values_list("unidade_id", flat=True))
        self.fields["unidades"].label_from_instance = lambda u: str(u) + ("" if u.pk in com_ponto_focal else " (sem ponto focal ativo)")
        tem = {n: v for n, v in listas.DADOS_BUSCA.items() if getattr(s, n)}
        self.fields["dados_busca"].choices = [(n, rotulo) for n, (rotulo, _) in tem.items()]
        hoje = timezone.localdate()
        self.initial = {
            "unidades": [s.campus_id] if s.campus_id else [], "dados_busca": [n for n, (_, padrao) in tem.items() if padrao],
            "providencia": {"CORRECAO": "CORRIGIR", "ANONIMIZACAO": "ELIMINAR", "ELIMINACAO": "ELIMINAR", "COMPARTILHAMENTO": "COMPARTILHAMENTO",
                            "REVOGACAO": "CESSAR"}.get(s.direito, "LOCALIZAR"),
            "prazo": max(hoje, min(prazos.somar_dias_uteis(hoje, 5), s.prazo)),
        } | self.initial

    def clean_prazo(self):
        p = self.cleaned_data["prazo"]
        if not timezone.localdate() <= p <= max(self.solicitacao.prazo, timezone.localdate()):
            raise forms.ValidationError(f"Use uma data entre hoje e o prazo do titular ({self.solicitacao.prazo:%d/%m/%Y}).")
        return p

    def clean(self):
        d = super().clean()
        if d.get("providencia") == "OUTRA" and not d.get("pergunta"):
            self.add_error("pergunta", "Descreva a providência.")
        return d


class RespostaDiligenciaForm(forms.Form):
    """Uma resposta por sistema ou arquivo da unidade: nenhum lugar fica sem busca declarada."""

    RESULTADO = [("", ELETIVO), ("SIM", "Localizei dados"), ("NAO", "Busquei e não há dados")]

    def __init__(self, *a, diligencia, **k):
        self.diligencia = diligencia
        super().__init__(*a, **k)
        anteriores = {c.local: c for c in diligencia.consultas.all()}
        self.locais = []
        for s in Sistema.da_unidade(diligencia.unidade):
            self._linha(f"s{s.pk}", s.nome, anteriores.pop(s.nome, None))
        outro = next(iter(anteriores.values()), None)
        self.sem_catalogo = not self.locais
        self.fields["outro_local"] = forms.CharField(
            label="Outro lugar consultado" + ("" if self.sem_catalogo else " (opcional)"), max_length=120, required=self.sem_catalogo, initial=outro and outro.local)
        self._linha("outro", "Resultado nesse outro lugar", outro, obrigatorio=False)
        self.fields["medida"] = forms.ChoiceField(label="Medida adotada", choices=VAZIO + list(listas.MEDIDAS_TOMADAS.items()), initial=diligencia.medida)
        self.fields["resposta"] = forms.CharField(
            label="Observações", required=False, max_length=5000, widget=forms.Textarea(attrs={"rows": 3}), initial=diligencia.resposta,
            help_text="Não copie aqui os dados do titular além do necessário.")

    def _linha(self, chave, rotulo, anterior, obrigatorio=True):
        if chave != "outro":
            self.locais.append((chave, rotulo))
        self.fields[f"r_{chave}"] = forms.ChoiceField(
            label=rotulo, choices=self.RESULTADO, required=obrigatorio, initial=("SIM" if anterior.localizou else "NAO") if anterior else "")
        self.fields[f"d_{chave}"] = SelecaoComOutro(
            label=f"Que dados há em: {rotulo}" if chave != "outro" else "Que dados há nesse outro lugar", opcoes=listas.CATEGORIAS_DADOS, required=False,
            attrs={"data-quando": f"r_{chave}=SIM"}, initial=anterior.dados if anterior else "")

    def clean(self):
        d = super().clean()
        if d.get("outro_local") and not d.get("r_outro"):
            self.add_error("r_outro", "Informe o resultado da busca nesse lugar.")
        if d.get("r_outro") and not d.get("outro_local"):
            self.add_error("outro_local", "Diga qual é o lugar.")
        for chave in [c for c, _ in self.locais] + ["outro"]:
            if d.get(f"r_{chave}") == "SIM" and not d.get(f"d_{chave}"):
                self.add_error(f"d_{chave}", "Marque que tipo de dado foi localizado.")
        if not d.get("resposta") and (d.get("medida") == "NAO_CUMPRIU" or self.diligencia.providencia == "OUTRA"):
            self.add_error("resposta", "Explique o que ocorreu.")
        return d

    def gravar(self, usuario):
        d, dados = self.diligencia, self.cleaned_data
        linhas = self.locais + ([("outro", dados["outro_local"])] if dados["outro_local"] else [])
        d.consultas.all().delete()
        Consulta.objects.bulk_create(Consulta(
            diligencia=d, local=nome, localizou=dados[f"r_{c}"] == "SIM", dados=dados[f"d_{c}"] if dados[f"r_{c}"] == "SIM" else "") for c, nome in linhas)
        d.localizou = "SIM" if any(dados[f"r_{c}"] == "SIM" for c, _ in linhas) else "NAO"
        d.medida, d.resposta, d.devolucao = dados["medida"], dados["resposta"], ""
        d.respondida_por, d.respondida_em = usuario, timezone.now()
        d.save()
        return d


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
            elif c.tipo == "multipla":
                f = SelecaoComOutro(opcoes=c.opcoes() if callable(c.opcoes) else c.opcoes, attrs=attrs, **comum)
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
        fields = ["username", "nome", "email", "cargo", "papel", "unidade", "is_active"]
        labels = {"username": "Matrícula (a mesma do SUAP)", "nome": "Nome completo", "papel": "Perfil de acesso", "is_active": "Conta ativa"}
        help_texts = {"username": "", "is_active": ""}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["nome"].required = True

    def clean(self):
        d = super().clean()
        if d.get("papel") in (Usuario.Papel.PONTO_FOCAL, Usuario.Papel.SERVIDOR) and not d.get("unidade"):
            self.add_error("unidade", "Este perfil só vê a própria unidade: informe qual é.")
        return d


class SistemaForm(forms.ModelForm):
    class Meta:
        model = Sistema
        fields = ["nome", "tipo", "descricao", "unidades", "ativo"]
        widgets = {"unidades": forms.CheckboxSelectMultiple}

    def clean_nome(self):
        nome = " ".join(self.cleaned_data["nome"].split())
        if ";" in nome:
            raise forms.ValidationError("Não use ponto e vírgula no nome.")
        return nome


class ImportacaoForm(forms.Form):
    """Uma linha por item: tipo; nome ou sigla; descrição ou nome."""

    linhas = forms.CharField(label="Lista", max_length=60000, widget=forms.Textarea(attrs={"rows": 14}))

    def clean_linhas(self):
        itens = []
        for n, linha in enumerate(self.cleaned_data["linhas"].splitlines(), 1):
            if not linha.strip() or linha.lstrip().startswith("#"):
                continue
            tipo, _, resto = linha.partition(";")
            nome, _, texto = (p.strip() for p in resto.partition(";"))
            tipo = tipo.strip().upper()
            if tipo not in ("SISTEMA", "FISICO", "CAMPUS", "UNIDADE"):
                raise forms.ValidationError(f"Linha {n}: comece com SISTEMA, FISICO, CAMPUS ou UNIDADE.")
            unidade = tipo in ("CAMPUS", "UNIDADE")
            if not nome or len(nome) > (30 if unidade else 120) or len(texto) > (200 if unidade else 300) or (unidade and not texto):
                raise forms.ValidationError(f"Linha {n}: falta o nome ou o texto é longo demais.")
            itens.append((tipo, nome, texto))
        return itens


class TokenForm(forms.ModelForm):
    escopos = forms.MultipleChoiceField(label="Permissões", choices=TokenAPI.ESCOPOS, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = TokenAPI
        fields = ["nome", "escopos", "expira_em"]
        widgets = {"expira_em": CampoData()}
