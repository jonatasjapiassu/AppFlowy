"""Categorias, perfis e a regra que decide quando perfis se cruzam.

Cada perfil diz o que fazer com algumas categorias. Combinados, vale a ordem abaixo, da mais forte
para a mais fraca:

1. travar     protege sempre; nenhum outro perfil libera (menor, saúde, vítima, credencial...)
2. preservar  mantém porque a análise depende disso (datas na prescrição, valores na licitação...)
3. proteger   troca por marcador
4. alertar    exige que a pessoa decida antes de gerar o texto
5. manter     deixa como está
"""
from dataclasses import dataclass

FORCA = {"travar": 5, "preservar": 4, "proteger": 3, "alertar": 2, "manter": 1}

# categoria: (rótulo na tela, base do marcador, ação quando nenhum perfil fala dela)
CATEGORIAS = {
    "PESSOA": ("Nome de pessoa", "PESSOA", "proteger"),
    "MENOR": ("Criança ou adolescente", "MENOR", "travar"),
    "CPF": ("CPF", "CPF", "travar"),
    "RG": ("RG ou identidade", "RG", "travar"),
    "DOCUMENTO": ("Outro documento pessoal", "DOCUMENTO", "travar"),
    "MATRICULA": ("Matrícula", "MATRICULA", "proteger"),
    "TELEFONE": ("Telefone", "TELEFONE", "proteger"),
    "EMAIL": ("E-mail", "EMAIL", "proteger"),
    "ENDERECO": ("Endereço", "ENDERECO", "proteger"),
    "CEP": ("CEP", "CEP", "proteger"),
    "CONTA": ("Conta bancária ou Pix", "CONTA", "travar"),
    "PLACA": ("Placa de veículo", "PLACA", "proteger"),
    "CREDENCIAL": ("Senha ou credencial", "CREDENCIAL", "travar"),
    "IP": ("Endereço IP", "IP", "proteger"),
    "VULNERABILIDADE": ("Detalhe de vulnerabilidade", "VULNERABILIDADE", "alertar"),
    "SAUDE": ("Dado de saúde", "DADO DE SAUDE", "travar"),
    "SENSIVEL": ("Outro dado sensível (raça, religião, política, sindicato, orientação sexual)", "DADO SENSIVEL", "travar"),
    "NASCIMENTO": ("Data de nascimento", "DATA DE NASCIMENTO", "proteger"),
    "IDADE": ("Idade", "IDADE", "alertar"),
    "DATA": ("Data de fato ou de ato", "DATA", "manter"),
    "HORARIO": ("Horário", "HORARIO", "manter"),
    "PROCESSO": ("Número de processo ou procedimento", "PROCESSO", "manter"),
    "VALOR": ("Valor em dinheiro", "VALOR", "manter"),
    "CNPJ": ("CNPJ", "CNPJ", "manter"),
    "EMPRESA": ("Empresa", "EMPRESA", "manter"),
    "ORGAO": ("Órgão ou entidade", "ORGAO", "manter"),
    "LOCAL": ("Lugar ou unidade", "LOCAL", "manter"),
}


@dataclass(frozen=True)
class Perfil:
    nome: str
    grupo: str
    descricao: str
    regras: dict


def _r(**acoes):
    """_r(travar="A B", alertar="C") -> {"A": "travar", ...}"""
    return {cat: acao for acao, cats in acoes.items() for cat in cats.split()}


PERFIS = {
    # --- De onde vem o documento
    "ministerio_publico": Perfil(
        "Ministério Público", "Origem", "Notícia de fato, procedimento preparatório, inquérito.",
        _r(preservar="DATA PROCESSO", alertar="LOCAL EMPRESA")),
    "corregedoria": Perfil(
        "Corregedoria", "Origem", "Sindicância, PAD, investigação preliminar sumária.",
        _r(travar="MATRICULA", preservar="DATA PROCESSO", alertar="LOCAL")),
    "ouvidoria": Perfil(
        "Denúncia e ouvidoria", "Origem", "Protege quem denuncia, inclusive por pistas indiretas.",
        _r(travar="PESSOA EMAIL TELEFONE IP", alertar="LOCAL ORGAO HORARIO")),
    "controle": Perfil(
        "CGU e TCU", "Origem", "Auditoria, maturidade e fragilidade institucional. Mantém achados, órgãos e valores.",
        _r(preservar="DATA PROCESSO VALOR ORGAO")),
    "seguranca": Perfil(
        "Segurança institucional", "Origem", "Esconde o que ajudaria um ataque: IP, credencial, falha ainda aberta.",
        _r(travar="IP VULNERABILIDADE CREDENCIAL", alertar="LOCAL")),
    "compras": Perfil(
        "Compras e licitações", "Origem", "Mantém empresa, CNPJ, valor e processo. Protege pessoas físicas.",
        _r(preservar="EMPRESA CNPJ VALOR PROCESSO DATA ORGAO")),
    # --- Do que trata
    "assedio_moral": Perfil(
        "Assédio moral", "Assunto", "Mantém a sequência dos fatos e pede decisão sobre lugar.",
        _r(travar="PESSOA", preservar="DATA", alertar="LOCAL IDADE")),
    "violencia_sexual": Perfil(
        "Assédio e importunação sexual", "Assunto", "Proteção máxima da vítima, com a dinâmica dos fatos preservada.",
        _r(travar="PESSOA NASCIMENTO ENDERECO TELEFONE EMAIL MATRICULA", proteger="LOCAL IDADE PROCESSO", alertar="ORGAO DATA HORARIO")),
    "jornada": Perfil(
        "Jornada, inassiduidade e abandono", "Assunto", "Mantém datas e horários, dos quais depende a contagem das faltas.",
        _r(preservar="DATA HORARIO")),
    "deveres": Perfil(
        "Deveres funcionais e atos contra a administração", "Assunto", "Mantém datas, valores e processos.",
        _r(preservar="DATA PROCESSO VALOR")),
    # --- O que a análise precisa
    "prescricao": Perfil(
        "Prescrição e prazos", "Análise", "Todas as datas e horários de fatos e atos ficam. A de nascimento, não.",
        _r(preservar="DATA HORARIO")),
    "menor": Perfil(
        "Menor de idade", "Análise", "Protege também escola, lugar e idade exata.",
        _r(travar="MENOR NASCIMENTO ENDERECO", proteger="IDADE LOCAL", alertar="ORGAO")),
    "saude": Perfil(
        "Saúde", "Análise", "Protege diagnóstico, atestado, medicamento e onde a pessoa se trata.",
        _r(travar="SAUDE", alertar="ORGAO")),
    # --- Para onde vai o texto
    "ia_externa": Perfil(
        "Inteligência artificial externa", "Destino", "O texto sai do seu controle: protege processo e pede decisão sobre lugar.",
        _r(proteger="PROCESSO IP PLACA", alertar="LOCAL VULNERABILIDADE")),
    "publicacao": Perfil(
        "Publicação ou transparência", "Destino", "Texto aberto a qualquer pessoa.",
        _r(proteger="IDADE", alertar="LOCAL")),
    "interno": Perfil(
        "Compartilhamento interno", "Destino", "Quem recebe já atua no caso. Mantém o número do processo.",
        _r(preservar="PROCESSO")),
}


def cruzar(escolhidos):
    """{categoria: (ação, [perfis que a determinaram])}. A lista vazia indica o padrão."""
    resultado = {}
    for cat, (_, _, padrao) in CATEGORIAS.items():
        votos = [(PERFIS[p].regras[cat], PERFIS[p].nome) for p in escolhidos if cat in PERFIS[p].regras]
        acoes = [a for a, _ in votos]
        # O padrão só perde para um perfil quando não é trava.
        vence = max(acoes + ([padrao] if padrao == "travar" or not acoes else []), key=FORCA.get)
        resultado[cat] = (vence, [nome for a, nome in votos if a == vence])
    return resultado


def sugerir(texto, contagem):
    """Perfis prováveis para o documento, a partir de expressões e do que foi encontrado."""
    from .texto import dobrar

    t = dobrar(texto)
    pistas = {
        "ministerio_publico": ("ministerio publico", "noticia de fato", "promotor", "inquerito civil", "procurador da republica"),
        "corregedoria": ("corregedoria", "sindicancia", "processo administrativo disciplinar", "investigacao preliminar", "comissao processante"),
        "ouvidoria": ("denunciante", "ouvidoria", "fala.br", "manifestacao anonima", "denuncia anonima"),
        "controle": ("tribunal de contas", "controladoria-geral", "acordao", "auditoria", "maturidade"),
        "seguranca": ("vulnerabilidade", "seguranca da informacao", "firewall", "cve-", "incidente cibernetico"),
        "compras": ("licitacao", "pregao", "contratada", "nota de empenho", "dispensa de licitacao"),
        "assedio_moral": ("assedio moral", "humilha", "constrangimento reiterado"),
        "violencia_sexual": ("assedio sexual", "importunacao sexual", "conotacao sexual", "abuso sexual", "estupro"),
        "jornada": ("jornada", "inassiduidade", "abandono de cargo", "faltas injustificadas", "folha de ponto"),
        "deveres": ("dever funcional", "deveres funcionais", "improbidade", "contra a administracao"),
        "prescricao": ("prescri", "decadencia", "intempestiv"),
    }
    achados = [p for p, termos in pistas.items() if any(x in t for x in termos)]
    if contagem.get("MENOR"):
        achados.append("menor")
    if contagem.get("SAUDE"):
        achados.append("saude")
    return achados
