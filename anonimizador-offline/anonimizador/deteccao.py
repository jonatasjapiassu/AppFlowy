"""Detecção: regras para números e expressões, modelo local para nomes, e contexto para papéis."""
import re
from dataclasses import dataclass

from .texto import dobrar, so_digitos

MODELO = "pt_core_news_md"


class ModeloAusente(Exception):
    pass


_nlp = None


def carregar_modelo():
    """Sem o modelo o programa não abre: detectar menos em silêncio seria pior que não detectar."""
    global _nlp
    if _nlp is None:
        import spacy

        try:
            _nlp = spacy.load(MODELO, exclude=["lemmatizer", "parser", "attribute_ruler", "morphologizer"])
        except OSError as e:
            raise ModeloAusente(f"O modelo {MODELO} não está instalado. Rode o instalador de novo.") from e
        _nlp.max_length = 10_000_000
    return _nlp


@dataclass
class Achado:
    ini: int
    fim: int
    cat: str
    papel: str = ""


# Na sobreposição de achados, vence a categoria de maior prioridade e o trecho vira a união dos dois.
PRIORIDADE = [
    "CREDENCIAL", "CPF", "CNPJ", "PROCESSO", "CONTA", "RG", "DOCUMENTO", "MATRICULA", "EMAIL", "TELEFONE", "CEP", "PLACA", "IP",
    "NASCIMENTO", "ENDERECO", "MENOR", "SAUDE", "SENSIVEL", "VULNERABILIDADE", "VALOR", "DATA", "HORARIO", "IDADE", "EMPRESA",
    "PESSOA", "ORGAO", "LOCAL",
]
_PRI = {c: i for i, c in enumerate(PRIORIDADE)}


def _digito(nums, pesos, base=11):
    r = sum(n * p for n, p in zip(nums, pesos)) % base
    return 0 if r < 2 else base - r


def cpf_ok(d):
    n = [int(c) for c in d]
    return len(n) == 11 and len(set(n)) > 1 and _digito(n[:9], range(10, 1, -1)) == n[9] and _digito(n[:10], range(11, 1, -1)) == n[10]


MESES = "janeiro|fevereiro|mar[çc]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
I = re.I
# (categoria, expressão, grupo que contém o dado). Número formatado errado continua protegido:
# um CPF com erro de digitação ainda aponta para uma pessoa.
REGRAS = [
    ("PROCESSO", re.compile(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b"), 0),
    ("PROCESSO", re.compile(r"\b\d{5}\.\d{6}[./]\d{4}-\d{2}\b"), 0),
    ("PROCESSO", re.compile(r"\b(?:processo|procedimento|inqu[ée]rito(?: civil)?|not[íi]cia de fato|sindic[âa]ncia|PAD|IPS|SIMP|protocolo)"
                            r"(?: administrativo| disciplinar| preparat[óo]rio)*\s*(?:n[.ºo°]*\s*)?:?\s*(\d[\d./-]{3,}\d)", I), 1),
    ("CNPJ", re.compile(r"\b[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}\b"), 0),
    ("CPF", re.compile(r"(?<![\d.])\d{3}[. ]\d{3}[. ]\d{3}[- ./]\d{2}(?!\d)"), 0),
    ("CPF", re.compile(r"\bCPF(?:/MF)?\W{0,4}(?:n[.ºo°]*\s*)?:?\s*([\d*Xx][\d*Xx.\- ]{8,14}[\d*Xx])", I), 1),
    ("RG", re.compile(r"\b(?:RG|R\.G\.|c[ée]dula de identidade|carteira de identidade|identidade)\W{0,4}(?:n[.ºo°]*\s*)?:?\s*"
                      r"([\d.]{5,12}[-\d Xx]{0,3}(?:\s*[-/]?\s*(?:SSP|SESP|SJSP|PC|DETRAN)\W?[A-Z]{2})?)", I), 1),
    ("DOCUMENTO", re.compile(r"\b(?:PIS|PASEP|NIS|NIT|CNH|CTPS|passaporte|t[íi]tulo de eleitor|cart[ãa]o SUS|CNS|OAB(?:/[A-Z]{2})?|CRM(?:/[A-Z]{2})?|"
                             r"prontu[áa]rio)\W{0,4}(?:n[.ºo°]*\s*)?:?\s*((?:[A-Z]{2}\s?)?\d[\d.\-/ ]{2,16}\d)", I), 1),
    ("MATRICULA", re.compile(r"\b(?:matr[íi]cula|mat\.|SIAPE|RA)\W{0,3}(?:funcional|SIAPE|n[.ºo°]*)?\W{0,3}(?:n[.ºo°]*\s*)?(\d[\d.\-]{3,15}\d)", I), 1),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), 0),
    ("TELEFONE", re.compile(r"(?<![\d./-])(?:\+?55\s?)?(?:\(0?\d{2}\)\s?|\b0?\d{2}\s)(?:9\s?)?\d{4}[-. ]\d{4}(?!\d)"), 0),
    ("TELEFONE", re.compile(r"\b(?:telefone|tel\.?|celular|cel\.?|fone|whats?app|ramal|contato)\W{0,4}(?:[ée]\s+|n[.ºo°]*\s*)?(\+?\(?\d[\d() .-]{2,17}\d)", I), 1),
    ("CEP", re.compile(r"(?<![\d.])\d{2}\.?\d{3}-\d{3}(?!\d)"), 0),
    ("CONTA", re.compile(r"\b(?:ag[êe]ncia|ag\.|conta(?:[- ]corrente| poupan[çc]a| banc[áa]ria)?|c/c)\W{0,4}(?:n[.ºo°]*\s*)?(\d[\d.]{1,12}(?:-[\dXx])?)", I), 1),
    ("CONTA", re.compile(r"\bchave pix\W{0,4}(\S+[^\s.,;])", I), 1),
    ("PLACA", re.compile(r"\b(?!CVE)[A-Z]{3}-?\d[A-Z0-9]\d{2}\b"), 0),
    ("CREDENCIAL", re.compile(r"\b(?:senha|password|token|chave de acesso|c[óo]digo de acesso)(?:\s+(?:era|[ée]|provis[óo]ria|do sistema|de acesso))*\s*[:=“\"']\s*([^\s\"”',;]{4,})", I), 1),
    ("CREDENCIAL", re.compile(r"\b(?:senha|password|token)\s+(?=[^\s,;]*\d)([^\s\"”',;]{4,})", I), 1),
    # Login formado pelo nome ("usuario nome.sobrenome") identifica a pessoa tanto quanto o nome.
    ("PESSOA", re.compile(r"\b(?:usu[áa]ri[oa]|login|user)\W{1,3}([a-z][a-z0-9-]*[._][a-z0-9._-]*[a-z0-9])\b(?!@)", I), 1),
    ("IP", re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d|\.\d)(?::\d{2,5})?"), 0),
    ("VULNERABILIDADE", re.compile(r"\bCVE-\d{4}-\d{4,}\b|\bporta(?:s)?\s+(?:TCP|UDP)?\s?\d{2,5}(?:\s+(?:aberta|exposta))?\b|"
                                   r"\b(?:sem corre[çc][ãa]o|sem atualiza[çc][ãa]o|desatualizad[oa]|acesso sem autentica[çc][ãa]o|inje[çc][ãa]o de SQL)\b", I), 0),
    ("NASCIMENTO", re.compile(rf"\b(?:nascid[oa]|nascimento|nasceu|D\.?N\.?)\b\W{{0,4}}(?:(?:em|aos|no dia|na data de)\s+)?"
                              rf"(\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{2,4}}|\d{{1,2}}º?\s+de\s+(?:{MESES})\s+de\s+\d{{4}})", I), 1),
    ("DATA", re.compile(rf"\b\d{{1,2}}[/.-]\d{{1,2}}[/.-](?:\d{{4}}|\d{{2}})\b(?!\d|\.\d)|\b\d{{1,2}}º?(?:\s*(?:e|a|,)\s*\d{{1,2}})*\s+de\s+(?:{MESES})(?:\s+de\s+\d{{4}})?|"
                        rf"\b(?:{MESES})(?:\s+de\s+|/)\d{{4}}\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b", I), 0),
    ("HORARIO", re.compile(r"\b(?:[01]?\d|2[0-3])(?::[0-5]\d(?::[0-5]\d)?|\s?h(?:oras)?(?:\s?[0-5]\d(?:\s?min)?)?)\b", I), 0),
    ("VALOR", re.compile(r"R\$\s?\d[\d.]*(?:,\d{2})?(?:\s(?:mil|milh[õo]es|milh[ãa]o|bilh[õo]es))?", I), 0),
    ("IDADE", re.compile(r"\b\d{1,3}\s*(?:\([^)]{3,30}\)\s*)?anos\s+(?:de idade|incompletos)|(?:\b(?:com|tinha|tem|contava)|,\s*de)\s+(\d{1,2}\s*(?:\([^)]{3,30}\)\s*)?anos)\b(?!\s+de\s+(?!idade))|(?<=,\s)\d{1,2}\sanos(?=[,;.)])", I), 0),
    ("ENDERECO", re.compile(
        r"\b(?:rua|avenida|av\.|travessa|alameda|rodovia|estrada|quadra|pra[çc]a)\s+[A-ZÀ-Ú0-9][^\n;]{2,90}?"
        r"(?:,?\s*(?:n[.ºo°]*\s*)?\d{1,5}(?!\d)(?:[^\n;.]{0,60}?(?:bairro|jardim|setor|centro|vila|apto\.?|apartamento|casa|bloco)\s?[A-ZÀ-Úa-z0-9][\wÀ-ú ]{0,30}){0,3}|(?=[.;\n]))", I), 0),
    ("EMPRESA", re.compile(r"\b(?:[A-ZÀ-Ú][\wÀ-ú&.-]*\s+(?:(?:de|da|do|das|dos|e|&)\s+)?){1,7}(?:LTDA|Ltda|S/A|S\.A\.|SA|EIRELI|Eireli|EPP|ME|MEI)\b\.?"), 0),
    ("SAUDE", re.compile(
        r"\bCID(?:-?1[01])?\W{0,3}[A-Z]\d{2}(?:\.\d{1,2})?\b|\b[A-Z]\d{2}\.\d\b|"
        r"\b(?:transtorno|s[íi]ndrome|epis[óo]dio)s?\s+(?:de\s+|do\s+|da\s+)?(?:[a-zà-ú-]+(?:\s+(?:de|do|da|e)\s+[a-zà-ú-]+|\s+(?:generalizada|depressiv[oa]|afetivo|bipolar|p[óo]s-traum[áa]tico|obsessivo))*)|"
        r"\b(?:depress[ãa]o|ansiedade generalizada|esquizofrenia|autismo|TDAH|c[âa]ncer|neoplasia|diabetes|hipertens[ãa]o arterial|epilepsia|HIV|aids|"
        r"soropositiv[oa]|hepatite|tuberculose|covid-19|gr[áa]vida|gravidez|gestante|aborto|depend[êe]ncia qu[íi]mica|alcoolismo|burnout|"
        r"idea[çc][ãa]o suicida|tentativa de suic[íi]dio|defici[êe]ncia (?:f[íi]sica|visual|auditiva|intelectual|mental)|"
        r"(?:tratamento|acompanhamento) (?:psiqui[áa]trico|psicol[óo]gico|oncol[óo]gico)|crises? de p[âa]nico|"
        r"fluoxetina|sertralina|clonazepam|rivotril|escitalopram|quetiapina|l[íi]tio)\b", I), 0),
    ("SENSIVEL", re.compile(
        r"\b(?:homossexual|heterossexual|bissexual|l[ée]sbica|gay|transexual|travesti|transg[êe]nero|orienta[çc][ãa]o sexual|"
        r"evang[ée]lic[oa]|cat[óo]lic[oa]|esp[íi]rita|umbandista|candomblecista|testemunha de jeov[áa]|judeu|judia|mu[çc]ulman[oa]|ate(?:u|ia)|"
        r"pard[oa]|pret[oa] autodeclarad[oa]|quilombola|ind[íi]gena da etnia \w+|"
        r"(?:filiad[oa]|militante|sindicalizad[oa])\s+(?:a[oà]?|d[oae])\s+(?:partido|sindicato|[A-Z]{2,})[\wÀ-ú ]{0,30})\b", I), 0),
]

_PART = r"(?:d[aeo]s?|e|D[AEO]S?|E)"
_CAP = r"[A-ZÀ-Ú][A-Za-zÀ-ú'’-]+"
_NOME = rf"{_CAP}(?:\s+(?:{_PART}\s+)?{_CAP}){{0,6}}"

PAPEIS = [
    ("MENOR", r"menor(?: de idade)?|crian[çc]a|adolescente|infante"),
    ("VITIMA", r"v[íi]timas?|ofendid[oa]|assediad[oa]"),
    ("DENUNCIANTE", r"denunciante|noticiante|manifestante|reclamante"),
    ("INVESTIGADO", r"investigad[oa]|acusad[oa]|sindicad[oa]|indiciad[oa]|denunciad[oa]|representad[oa]|noticiad[oa]|processad[oa]|assediador[a]?|autor(?:a)? do fato"),
    ("TESTEMUNHA", r"testemunhas?|depoente|declarante|informante"),
    ("AUTORIDADE", r"promotor[a]?(?: de justi[çc]a)?|procurador[a]?(?: da rep[úu]blica| federal)?|ju[íi]z[a]?|delegad[oa]|corregedor[a]?|auditor[a]?|relator[a]?|"
                   r"ministr[oa]|reitor[a]?|pr[óo]-reitor[a]?|presidente(?: da comiss[ãa]o)?|pregoeir[oa]|fiscal(?: do contrato)?|membr[oa](?: da comiss[ãa]o)?|secret[áa]ri[oa]"),
    ("ESTUDANTE", r"estudante|alun[oa]|discente|acad[êe]mic[oa]"),
    ("SERVIDOR", r"servidor[a]?|professor[a]?|docente|t[ée]cnic[oa](?: administrativ[oa])?|diretor[a]?|coordenador[a]?|chefe|assistente|colega"),
    ("ADVOGADO", r"advogad[oa]|defensor[a]?|procurador constitu[íi]do"),
    ("PROFISSIONAL_SAUDE", r"m[ée]dic[oa]|psic[óo]log[oa]|enfermeir[oa]|psiquiatra"),
]
_TRAT = r"(?:Sr|Sra|Srta|Dr|Dra|Prof|Profa|Senhor|Senhora|Doutor|Doutora|Dona)\.?"
_PAPEL_ANTES = {p: re.compile(rf"\b(?:{e})\b(?:\s+(?:federal|efetiv[oa]|substitut[oa]|estadual|geral))?[\s,:]+(?:(?:[oa]|chamad[oa]|identificad[oa] como|de nome|{_TRAT})\s+)*$", I) for p, e in PAPEIS}
# "a vítima, a servidora Fulana": o papel no caso vale mais que o cargo. Com "à" ou "ao" antes, o nome
# pode ser de quem falou com ela ("disse à vítima, o servidor Fulano, que..."), e fica só o cargo.
_CARGO = "|".join(e for p, e in PAPEIS if p in ("AUTORIDADE", "ESTUDANTE", "SERVIDOR", "PROFISSIONAL_SAUDE"))
_PAPEL_E_CARGO = {p: re.compile(rf"(?<!\bà )(?<!\bàs )(?<!\bao )(?<!\baos )\b(?:{e})\b,?\s+(?:[oa]\s+)?(?:{_CARGO})\b(?:\s+(?:federal|efetiv[oa]|substitut[oa]|estadual))?"
                                 rf"[\s,:]+(?:{_TRAT}\s+)?$", I) for p, e in PAPEIS if p in ("VITIMA", "DENUNCIANTE", "INVESTIGADO", "TESTEMUNHA")}
_PAPEL_DEPOIS = {p: re.compile(rf"^\s*(?:,|\(|-|–)\s*(?:(?:na condi[çc][ãa]o de|na qualidade de|[oa]|como|ora|tamb[ée]m|suposta?o?|ent[ãa]o)\s+)*(?:{e})\b", I) for p, e in PAPEIS}

_GATILHO = re.compile(
    rf"(?:\b(?i:{'|'.join(e for _, e in PAPEIS)})\b(?:\s+(?i:federal|efetiv[oa]|substitut[oa]|estadual))?(?:\s*[,:]\s*|\s+)|\b{_TRAT}\s+|"
    rf"\b(?i:nome(?: completo)?|assinado (?:eletronicamente |digitalmente )?por|filh[oa] de|m[ãa]e|pai|genitora?|c[ôo]njuge|espos[oa]|interessad[oa]|requerente|respons[áa]vel)\s*:?\s+)"
    rf"(?:(?i:[oa]|e|{_TRAT})\s+)*(?P<n>{_NOME})")

PRENOMES = set(dobrar(
    "Adriana Adriano Ailton Alan Alana Alberto Alessandra Alessandro Alex Alexandre Alice Aline Amanda Ana Anderson Andre Andrea Andreia Andressa "
    "Angela Angelica Antonia Antonio Aparecida Arthur Augusto Barbara Beatriz Benedito Bernardo Bianca Breno Bruna Bruno Caio Camila Carla Carlos "
    "Carolina Caroline Cassia Catarina Cecilia Celia Celso Cesar Cicero Clara Claudia Claudio Cleber Cleide Cleiton Cristiane Cristiano Cristina Daiane "
    "Daniel Daniela Danilo Davi David Debora Denise Diego Diogo Douglas Eder Edilson Edna Edson Eduarda Eduardo Elaine Eliana Eliane Elias Elisa "
    "Elisangela Elizabeth Emanuel Emerson Enzo Erica Erick Estela Evandro Everton Fabiana Fabiano Fabio Fabricio Felipe Fernanda Fernando Flavia Flavio "
    "Francisca Francisco Gabriel Gabriela Geraldo Gilberto Gilmar Gilson Giovana Gisele Giulia Gloria Guilherme Gustavo Heitor Helena Helio Henrique Hugo "
    "Igor Ingrid Iolanda Irene Isabel Isabela Isadora Ivan Ivone Jair Janaina Jaqueline Jefferson Jessica Joana Joao Joaquim Joel Jonas Jorge Jose "
    "Josefa Josiane Joyce Juliana Juliano Julia Julio Junior Jussara Karen Karina Katia Kelly Laercio Larissa Laura Leandro Leonardo Leticia Lidia Livia "
    "Lorena Luan Luana Lucas Lucia Luciana Luciano Luis Luisa Luiz Luiza Luzia Maicon Manoel Manuel Marcela Marcelo Marcia Marcio Marco Marcos Margarida "
    "Maria Mariana Marina Mario Marlene Marta Mateus Matheus Mauricio Mauro Mayara Michel Michele Miguel Milena Milton Miriam Moacir Monica Murilo "
    "Natalia Nathalia Neide Nelson Neusa Nicolas Nilson Nilton Odair Olga Orlando Osvaldo Otavio Pablo Patricia Paula Paulo Pedro Priscila Rafael Rafaela "
    "Raimunda Raimundo Raquel Raul Rebeca Regina Reginaldo Reinaldo Renan Renata Renato Ricardo Rita Roberta Roberto Rodrigo Rogerio Romario Ronaldo "
    "Rosa Rosana Rosangela Rosemeire Rosilene Rubens Ruth Samara Samuel Sandra Sandro Sara Sebastiana Sebastiao Sergio Sheila Silvana Silvia Silvio Simone "
    "Solange Sonia Sophia Sofia Stefany Sueli Suzana Tais Talita Tania Tatiana Tatiane Teresa Terezinha Thais Thiago Tiago Valdir Valeria Valter Vanderlei "
    "Vanessa Vera Veronica Vicente Victor Vinicius Vitor Vitoria Viviane Wagner Walter Wanderson Washington Wellington Wesley William Willian Yasmin Yuri"
).split())
_COM_PRENOME = re.compile(rf"\b{_CAP}(?:\s+(?:{_PART}\s+)?{_CAP}){{1,6}}")

# Palavras que não pertencem a nome de pessoa: cortam o trecho encontrado.
NAO_NOME = set(dobrar(
    "administracao administrativa administrativo advocacia ambiente anexo apuracao art artigo ata auditoria autos boletim camara campus capitulo cidade "
    "civil codigo comarca comissao conselho considerando constituicao contrato controladoria coordenacao corregedoria curso decisao declaracao decreto "
    "delegacia departamento despacho diretoria disciplinar edital empresa escola estado etica fato federal gabinete gestao governo informacao inquerito "
    "instituto investigacao justica lei licitacao medida ministerio municipal municipio nacional noticia notificacao oficio ouvidoria parecer pessoal "
    "policia portaria pregao preliminar prefeitura presidencia processo procuradoria promotoria pro-reitoria publica publico recursos regimento regional "
    "registro relatorio republica resolucao reuniao secretaria senado seguranca setor sindicancia sistema sumaria superior termo tribunal uniao unidade "
    "universidade vara segunda terca quarta quinta sexta sabado domingo objeto assunto referencia prezado prezada senhor senhora sr sra dr dra prof profa "
    "vitima denunciante investigado investigada acusado acusada testemunha menor servidor servidora professor professora aluno aluna estudante docente "
    "discente promotor promotora procurador procuradora juiz juiza delegado delegada corregedor corregedora presidente diretor diretora coordenador "
    "coordenadora tecnico tecnica nome cpf rg siape matricula data hora local endereco telefone email fatos conclusao introducao ementa cargo efetivo "
    "nota empenho siafi suap sei simp pad ips cgu tcu mpf mpt anpd lgpd janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro "
    "dezembro bairro rua avenida centro laboratorio biblioteca bloco sala que quando durante conforme segundo apos em no na os as ao aos para por com foi "
    "nao sim depoente declarante interessado interessada requerente representante relator relatora fiscal pregoeiro pregoeira membro secretario reitor "
    "reitora chefe assistente advogado advogada medico medica psicologa psicologo adolescente crianca mae pai filho filha consta trata sobre cumprimento jornada contato nota "
    "genitor genitora colega sigilo restrito urgente oitiva despacho termo relato depoimento representacao indiciacao citacao intimacao mandado").split())


def _aparar(texto, ini, fim):
    """Maior trecho contínuo sem palavra institucional, sem partícula nas pontas."""
    melhor, atual = None, []
    for m in list(re.finditer(r"[\wÀ-ú'’-]+", texto[ini:fim])) + [None]:
        sobrenome = m and atual and dobrar(m.group()) == "filho"
        if m and (sobrenome or dobrar(m.group()) not in NAO_NOME) and not m.group().isdigit():
            atual.append(m)
            continue
        while atual and (dobrar(atual[-1].group()) in ("de", "da", "do", "das", "dos", "e") or not atual[-1].group()[0].isupper()):
            atual.pop()
        while atual and not atual[0].group()[0].isupper():
            atual.pop(0)
        if atual and (melhor is None or len(atual) > len(melhor)):
            melhor = atual
        atual = []
    if not melhor or len(melhor[0].group()) < 3 and len(melhor) == 1:
        return None
    return ini + melhor[0].start(), ini + melhor[-1].end()


def _nomes(texto):
    achados = []

    def nome(i, f):
        if a := _aparar(texto, i, f):
            achados.append(Achado(*a, "PESSOA"))

    for m in _GATILHO.finditer(texto):
        nome(*m.span("n"))
    for m in _COM_PRENOME.finditer(texto):
        for t in re.finditer(r"[\wÀ-ú]+", m.group()):
            if dobrar(t.group()) in PRENOMES:
                if len(m.group()[t.start():].split()) > 1:
                    nome(m.start() + t.start(), m.end())
                break
    nlp = carregar_modelo()
    # O modelo erra em trechos todos em maiúsculas: esses também passam com iniciais maiúsculas.
    variante = re.sub(r"[A-ZÀ-Ú]{3,}(?:\s+[A-ZÀ-Ú]{2,})+", lambda m: "".join(
        p.capitalize() if len(p.capitalize()) == len(p) else p for p in re.split(r"(\s+)", m.group())), texto)
    for versao in {texto, variante}:
        for ini in range(0, len(versao), 50_000):
            # Blocos sobrepostos, para não partir um nome na emenda.
            for e in nlp(versao[ini:ini + 50_400]).ents:
                i, f = ini + e.start_char, ini + e.end_char
                if e.label_ == "PER":
                    nome(i, f)
                elif e.label_ in ("ORG", "LOC") and "\n" not in e.text and len(e.text) > 3 and texto[i].isupper() \
                        and dobrar(e.text.strip()) not in NAO_NOME:
                    achados.append(Achado(i, f, "ORGAO" if e.label_ == "ORG" else "LOCAL"))
    return achados


_LOCAL = re.compile(r"\b(?:Campus|C[âa]mpus|Escola|Col[ée]gio|Creche|Hospital|Cl[íi]nica|UBS|Laborat[óo]rio|Sala|Bloco)\s+(?:(?:Avan[çc]ado|Municipal|Estadual|d[aeo]s?|n[.ºo°]*)\s+)*[A-ZÀ-Ú0-9][\wÀ-ú]*(?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ú][\wÀ-ú]+){0,4}")


_IDADE_DEPOIS = re.compile(r"^\s*[,(]\s*(?:(?:de|com)\s+)?(\d{1,2})\s*(?:\([^)]{3,30}\)\s*)?anos\b(?!\s+de\s+(?!idade))", I)


def papel_no_contexto(texto, ini, fim):
    antes, depois = texto[max(0, ini - 70):ini], texto[fim:fim + 60]
    if (m := _IDADE_DEPOIS.search(depois)) and int(m[1]) < 18:
        return "MENOR"
    for p, _ in PAPEIS:
        if p in _PAPEL_E_CARGO and _PAPEL_E_CARGO[p].search(antes) or _PAPEL_ANTES[p].search(antes) or _PAPEL_DEPOIS[p].search(depois):
            return p
    return ""


def unir(achados):
    """Resolve sobreposição pela união, para nunca deixar uma ponta de dado à mostra."""
    saida = []
    for a in sorted(achados, key=lambda a: (a.ini, -a.fim)):
        if saida and a.ini < saida[-1].fim:
            u = saida[-1]
            if _PRI[a.cat] < _PRI[u.cat]:
                u.cat, u.papel = a.cat, a.papel
            u.fim = max(u.fim, a.fim)
        else:
            saida.append(Achado(a.ini, a.fim, a.cat, a.papel))
    return saida


def identificadores(texto):
    achados = []
    for cat, regra, grupo in REGRAS:
        for m in regra.finditer(texto):
            i, f = m.span(grupo)
            while f > i and texto[f - 1] in " .,;-" and cat != "EMPRESA":
                f -= 1
            if f > i:
                achados.append(Achado(i, f, cat))
    for m in re.finditer(r"(?<![\d.,/-])\d{11}(?![\d/-])", texto):
        if cpf_ok(m.group()):
            achados.append(Achado(*m.span(), "CPF"))
    return achados


def detectar(texto):
    achados = identificadores(texto)
    # Data colada ao número do processo ou a endereço não é data: a prioridade resolve em unir().
    achados += [Achado(*m.span(), "LOCAL") for m in _LOCAL.finditer(texto)]
    nomes = _nomes(texto)
    for a in nomes:
        if a.cat == "PESSOA":
            a.papel = papel_no_contexto(texto, a.ini, a.fim)
            if a.papel == "MENOR":
                a.cat = "MENOR"
    # Nome dentro de instituição ("Escola Pedro Alves") é lugar, não pessoa.
    instituicoes = [m.span() for m in _LOCAL.finditer(texto)]
    nomes = [a for a in nomes if a.cat != "PESSOA" or a.papel or not any(i < a.ini and a.fim <= f for i, f in instituicoes)]
    return unir(achados + nomes)


__all__ = ["Achado", "ModeloAusente", "carregar_modelo", "cpf_ok", "detectar", "identificadores", "so_digitos", "unir"]
