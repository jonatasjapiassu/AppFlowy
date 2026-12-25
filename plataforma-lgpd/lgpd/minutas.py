"""Catálogo de minutas.

Cada modelo descreve os campos da página, os parágrafos do documento e as travas de emissão.
Para criar uma minuta nova, acrescente um Modelo a CATALOGO: a tela, a prévia, o PDF e a
assinatura passam a funcionar sem outra alteração.
"""
from dataclasses import dataclass, field
from typing import Callable

from .listas import CATEGORIAS_DADOS, DESTINATARIOS, FINALIDADES, ORIGENS
from .models import Sistema

ELETIVO = "— selecione —"


@dataclass(frozen=True)
class Campo:
    nome: str
    rotulo: str
    tipo: str = "area"  # texto, area, data, escolha, multipla
    obrigatorio: bool = True
    ajuda: str = ""
    opcoes: tuple | list | Callable = ()  # em "multipla", lista de textos ou função que a devolve
    quando: tuple = ()  # (campo, valor): só aparece e só é exigido nessa condição


@dataclass(frozen=True)
class Modelo:
    chave: str
    titulo: str
    contexto: str  # solicitacao, operacao, incidente, avulso
    resumo: str
    campos: tuple
    paragrafos: tuple  # texto, ou (condição(dados) -> bool, texto)
    destinatario: str = ""
    direitos: tuple = ()  # vazio = qualquer direito
    exige_identidade: bool = True
    desfecho: bool = True
    travas: Callable = field(default=lambda dados, obj: [])


def _se(campo, *valores):
    return lambda d: d.get(campo) in valores


def _tem(campo):
    return lambda d: bool(d.get(campo))


# --- Travas próprias de cada minuta -------------------------------------------------------------

def _trava_agentes(dados, s):
    if dados.get("houve_compartilhamento") == "SIM" and not dados.get("agentes_comunicados"):
        return ["Informe os agentes comunicados: a correção, a eliminação, a anonimização e o bloqueio devem ser "
                "repetidos por quem recebeu os dados (LGPD, art. 18, § 6º)."]
    return []


def _trava_acesso(dados, s):
    if dados.get("existe") == "SIM" and not (dados.get("dados") and dados.get("finalidade") and dados.get("origem")):
        return ["A declaração completa deve indicar a origem dos dados, os critérios utilizados e a finalidade (LGPD, art. 19, II)."]
    if dados.get("existe") == "SIM" and s.direito == "ACESSO" and not dados.get("teor"):
        return ["O pedido é de acesso: informe o teor dos dados ou como eles serão entregues (LGPD, art. 18, II)."]
    return []


def _trava_prorrogacao(dados, s):
    from .prazos import admite_prorrogacao

    if not admite_prorrogacao(s.direito):
        return ["O prazo deste direito não admite prorrogação."]
    if s.prorrogada:
        return ["O prazo desta solicitação já foi prorrogado uma vez."]
    if s.dias_restantes < 0:
        return ["O prazo já venceu e não pode mais ser prorrogado."]
    return []


def _trava_incidente(dados, i):
    campos = ("natureza_dados", "titulares", "total_titulares", "medidas_previas", "medidas_adotadas", "riscos")
    faltam = [str(i._meta.get_field(c).verbose_name) for c in campos if not getattr(i, c)]
    e = [f"Complete no registro do incidente: {'; '.join(faltam)}."] if faltam else []
    if i.risco_relevante is not True:
        e.append("A comunicação pressupõe a conclusão de que o incidente pode acarretar risco ou dano relevante.")
    return e


SIM_NAO = (("SIM", "Sim"), ("NAO", "Não"))
COMPARTILHOU = (
    Campo("houve_compartilhamento", "Os dados haviam sido compartilhados com outros agentes?", "escolha", opcoes=SIM_NAO),
    Campo("agentes_comunicados", "Agentes comunicados e data da comunicação", "multipla", opcoes=DESTINATARIOS, quando=("houve_compartilhamento", "SIM"),
          obrigatorio=False, ajuda="Use “Outro” para a data. Se a comunicação for impossível ou de esforço desproporcional, demonstre ali o motivo."),
)
P_COMPARTILHOU = (
    (_tem("agentes_comunicados"),
     "Quanto aos agentes de tratamento com os quais os dados haviam sido compartilhados, na forma do art. 18, § 6º, da LGPD, "
     "informa-se: {agentes_comunicados}"),
)
ABERTURA = "Em atenção à solicitação de protocolo {protocolo}, registrada em {data_solicitacao}, presta-se a resposta a seguir."
PETICAO = ("Caso discorde desta resposta, a pessoa titular pode pedir o seu reexame ao encarregado e peticionar perante a "
           "Agência Nacional de Proteção de Dados, conforme o art. 18, § 1º, da LGPD.")


CATALOGO = [
    # ------------------------------------------------------------------ Respostas ao titular
    Modelo(
        "resposta_acesso", "Resposta: confirmação de tratamento e acesso aos dados", "solicitacao",
        "Declaração clara e completa prevista no art. 19, II.",
        (
            Campo("existe", "A instituição trata dados do titular?", "escolha", opcoes=SIM_NAO),
            Campo("locais", "Sistemas e arquivos consultados", "multipla", opcoes=Sistema.nomes,
                  ajuda="Já vem com o que as unidades consultaram."),
            Campo("dados", "Dados tratados", "multipla", opcoes=CATEGORIAS_DADOS, quando=("existe", "SIM"), ajuda="Já vem com o que as unidades localizaram."),
            Campo("teor", "Teor dos dados ou forma de entrega", obrigatorio=False, quando=("existe", "SIM"),
                  ajuda="Exigido no pedido de acesso. Informe só os dados do próprio titular e retire os de terceiros."),
            Campo("origem", "Origem dos dados", "multipla", opcoes=ORIGENS, quando=("existe", "SIM")),
            Campo("finalidade", "Finalidade do tratamento", "multipla", opcoes=FINALIDADES, quando=("existe", "SIM")),
            Campo("criterios", "Critérios utilizados no tratamento", quando=("existe", "SIM")),
            Campo("compartilhamento", "Compartilhado com", "multipla", opcoes=DESTINATARIOS, obrigatorio=False, quando=("existe", "SIM")),
            Campo("guarda", "Prazo de guarda", quando=("existe", "SIM")),
        ),
        (
            ABERTURA,
            "Foram realizadas buscas nos seguintes locais: {locais}",
            (_se("existe", "NAO"), "Não foi localizado registro de dados pessoais em nome da pessoa titular nos locais consultados, "
                                   "o que se declara na forma do art. 19, II, da LGPD."),
            (_se("existe", "SIM"), "Confirma-se que a instituição trata dados pessoais da pessoa titular."),
            (_tem("dados"), "São tratados os seguintes dados: {dados}"),
            (_tem("teor"), "Quanto ao teor desses dados: {teor}"),
            (_tem("origem"), "Os dados têm a seguinte origem: {origem}"),
            (_tem("finalidade"), "O tratamento tem a seguinte finalidade: {finalidade}"),
            (_tem("criterios"), "O tratamento observa os seguintes critérios: {criterios}"),
            (_tem("compartilhamento"), "Houve uso compartilhado com: {compartilhamento}"),
            (_tem("guarda"), "Os dados são conservados pelo seguinte prazo: {guarda}"),
            PETICAO,
        ),
        destinatario="titular", direitos=("CONFIRMACAO", "ACESSO"), travas=_trava_acesso,
    ),
    Modelo(
        "resposta_correcao", "Resposta: correção de dados", "solicitacao", "Comunica a correção realizada (art. 18, III).",
        (
            Campo("corrigidos", "O que foi corrigido", "multipla", opcoes=CATEGORIAS_DADOS, ajuda="Detalhe em “Outro”. " "Ex.: endereço residencial atualizado conforme comprovante."),
            Campo("sistema", "Sistemas em que a correção foi feita", "multipla", opcoes=Sistema.nomes),
            Campo("data", "Data da correção", "data"),
        ) + COMPARTILHOU,
        (
            ABERTURA,
            "Constatada a necessidade de retificação, foi corrigido o seguinte: {corrigidos}",
            "A correção foi realizada em {data}, nos seguintes sistemas: {sistema}",
        ) + P_COMPARTILHOU + (PETICAO,),
        destinatario="titular", direitos=("CORRECAO",), travas=_trava_agentes,
    ),
    Modelo(
        "resposta_eliminacao", "Resposta: eliminação, anonimização ou bloqueio", "solicitacao",
        "Comunica a providência adotada sobre os dados (art. 18, IV e VI).",
        (
            Campo("medida", "Medida adotada", "escolha", opcoes=(
                ("eliminação", "Eliminação"), ("anonimização", "Anonimização"), ("bloqueio", "Bloqueio"))),
            Campo("alcance", "Dados alcançados", "multipla", opcoes=CATEGORIAS_DADOS),
            Campo("sistema", "Sistemas e arquivos alcançados, inclusive cópias de segurança", "multipla", opcoes=Sistema.nomes),
            Campo("data", "Data da medida", "data"),
            Campo("conservados", "Dados conservados e hipótese do art. 16", obrigatorio=False,
                  ajuda="Preencha se parte dos dados precisar ser mantida. Nesse caso, conclua como atendida em parte."),
        ) + COMPARTILHOU,
        (
            ABERTURA,
            "O pedido foi acolhido, com a {medida} dos seguintes dados: {alcance}",
            "A medida foi executada em {data} e alcançou os seguintes sistemas e arquivos: {sistema}",
            (_tem("conservados"), "Permanecem conservados, com fundamento no art. 16 da LGPD, os seguintes dados: {conservados}"),
        ) + P_COMPARTILHOU + (PETICAO,),
        destinatario="titular", direitos=("ANONIMIZACAO", "ELIMINACAO", "REVOGACAO", "OPOSICAO"), travas=_trava_agentes,
    ),
    Modelo(
        "resposta_revogacao", "Resposta: revogação do consentimento", "solicitacao",
        "Registra a revogação e seus efeitos (art. 8º, § 5º, e art. 18, IX).",
        (
            Campo("tratamento", "Tratamento cujo consentimento foi revogado"),
            Campo("data", "Data em que o tratamento cessou", "data"),
            Campo("destino", "Destino dos dados já coletados"),
        ),
        (
            ABERTURA,
            "Fica registrada a revogação do consentimento para o seguinte tratamento: {tratamento}",
            "O tratamento com base nesse consentimento cessou em {data}.",
            "Os tratamentos realizados antes da revogação permanecem válidos enquanto não houver requerimento de eliminação, "
            "conforme o art. 8º, § 5º, da LGPD.",
            "Os dados já coletados terão o seguinte destino: {destino}",
            PETICAO,
        ),
        destinatario="titular", direitos=("REVOGACAO",),
    ),
    Modelo(
        "resposta_compartilhamento", "Resposta: entidades com as quais houve compartilhamento", "solicitacao",
        "Informa destinatários públicos e privados (art. 18, VII).",
        (
            Campo("houve", "Houve uso compartilhado?", "escolha", opcoes=SIM_NAO),
            Campo("entidades", "Entidades, dados e finalidade de cada compartilhamento", quando=("houve", "SIM")),
            Campo("fundamento", "Fundamento do compartilhamento", quando=("houve", "SIM")),
        ),
        (
            ABERTURA,
            (_se("houve", "NAO"), "Não houve uso compartilhado dos dados pessoais da pessoa titular com entidades públicas ou privadas."),
            (_tem("entidades"), "Os dados pessoais foram compartilhados nos seguintes termos: {entidades}"),
            (_tem("fundamento"), "O compartilhamento tem o seguinte fundamento: {fundamento}"),
            PETICAO,
        ),
        destinatario="titular", direitos=("COMPARTILHAMENTO",),
    ),
    Modelo(
        "resposta_portabilidade", "Resposta: portabilidade", "solicitacao", "Comunica a entrega dos dados (art. 18, V).",
        (
            Campo("dados", "Conjunto de dados entregue", "multipla", opcoes=CATEGORIAS_DADOS),
            Campo("formato", "Formato e meio de entrega", "texto"),
            Campo("data", "Data da entrega", "data"),
        ),
        (
            ABERTURA,
            "Foi disponibilizado para portabilidade o seguinte conjunto de dados: {dados}",
            "A entrega ocorreu em {data}, no seguinte formato e meio: {formato}",
            "Não integram o conjunto os dados já anonimizados pela instituição, conforme o art. 18, § 7º, da LGPD.",
            PETICAO,
        ),
        destinatario="titular", direitos=("PORTABILIDADE",),
    ),
    Modelo(
        "resposta_revisao", "Resposta: revisão de decisão automatizada", "solicitacao", "Informa critérios e o resultado da revisão (art. 20).",
        (
            Campo("decisao", "Decisão revista"),
            Campo("criterios", "Critérios e procedimentos utilizados na decisão automatizada"),
            Campo("resultado", "Resultado da revisão", "escolha", opcoes=(("mantida", "Mantida"), ("modificada", "Modificada"))),
            Campo("motivos", "Motivos do resultado"),
        ),
        (
            ABERTURA,
            "Foi revista a seguinte decisão: {decisao}",
            "A decisão automatizada utilizou os seguintes critérios e procedimentos: {criterios}",
            "Após a revisão, a decisão foi {resultado}, pelos seguintes motivos: {motivos}",
            PETICAO,
        ),
        destinatario="titular", direitos=("REVISAO",),
    ),
    Modelo(
        "resposta_esclarecimento", "Resposta: esclarecimento, oposição ou reclamação", "solicitacao",
        "Atende dúvidas, reclamações, oposição e informação sobre a negativa de consentimento.",
        (
            Campo("sintese", "Síntese do que foi pedido"),
            Campo("resposta", "Esclarecimento prestado"),
            Campo("providencias", "Providências adotadas", obrigatorio=False),
        ),
        (
            ABERTURA,
            "A manifestação trata do seguinte: {sintese}",
            "Sobre o assunto, esclarece-se: {resposta}",
            (_tem("providencias"), "Foram adotadas as seguintes providências: {providencias}"),
            PETICAO,
        ),
        destinatario="titular", direitos=("RECLAMACAO", "INFO_CONSENTIMENTO", "OPOSICAO"),
    ),
    Modelo(
        "resposta_negativa", "Resposta: impossibilidade de atendimento", "solicitacao",
        "Indica as razões de fato ou de direito (art. 18, § 4º, II).",
        (
            Campo("alcance", "O que não será atendido"),
            Campo("razao", "Natureza do impedimento", "escolha", opcoes=(
                ("a conservação dos dados é autorizada para o cumprimento de obrigação legal ou regulatória, nos termos do art. 16, I, da LGPD",
                 "Conservação por obrigação legal ou regulatória (art. 16, I)"),
                ("a conservação dos dados é autorizada para estudo por órgão de pesquisa, nos termos do art. 16, II, da LGPD",
                 "Conservação para pesquisa (art. 16, II)"),
                ("o tratamento não tem o consentimento como fundamento, de modo que não incide a eliminação prevista no art. 18, VI, da LGPD",
                 "Tratamento não baseado em consentimento (art. 18, VI)"),
                ("o atendimento exporia dados pessoais de terceiros", "Exposição de dados de terceiros"),
                ("há impedimento de fato, descrito a seguir", "Impedimento de fato"),
            )),
            Campo("detalhe", "Razões aplicadas ao caso concreto", ajuda="Evite fórmula genérica: descreva o fato e a norma da guarda, se houver."),
        ),
        (
            ABERTURA,
            "Não é possível atender ao seguinte: {alcance}",
            "O impedimento decorre de que {razao}.",
            "No caso concreto, verificou-se: {detalhe}",
            PETICAO,
        ),
        destinatario="titular",
    ),
    Modelo(
        "resposta_nao_agente", "Resposta: a instituição não é agente de tratamento", "solicitacao",
        "Informa e, sempre que possível, indica o agente (art. 18, § 4º, I).",
        (
            Campo("motivo", "Por que a instituição não é agente de tratamento desses dados"),
            Campo("agente", "Agente de tratamento e canal de contato", obrigatorio=False),
        ),
        (
            ABERTURA,
            "A instituição não é agente de tratamento dos dados a que se refere o pedido, pelo seguinte motivo: {motivo}",
            (_tem("agente"), "O pedido deve ser dirigido ao seguinte agente de tratamento: {agente}"),
            (lambda d: not d.get("agente"), "Não foi possível identificar o agente responsável com as informações disponíveis."),
            PETICAO,
        ),
        destinatario="titular",
    ),
    Modelo(
        "pedido_identidade", "Pedido de comprovação de identidade", "solicitacao",
        "Protege o titular contra a entrega de dados a terceiro.",
        (
            Campo("meio", "Meio de comprovação oferecido", ajuda="Peça o mínimo necessário e evite cópia de documento."),
            Campo("data_limite", "Data-limite", "data"),
        ),
        (
            "A solicitação de protocolo {protocolo}, registrada em {data_solicitacao}, depende da confirmação da identidade de quem a apresentou.",
            "A exigência protege a própria pessoa titular, pois impede que seus dados sejam entregues a terceiro.",
            "A comprovação pode ser feita até {data_limite}, pelo seguinte meio: {meio}",
            "Sem a comprovação, a solicitação será encerrada, sem prejuízo de novo pedido a qualquer momento.",
        ),
        destinatario="titular", exige_identidade=False,
    ),
    Modelo(
        "prorrogacao", "Comunicação de prorrogação de prazo", "solicitacao",
        "Prorroga por 10 dias, uma única vez, com justificativa expressa. A assinatura já altera o prazo.",
        (Campo("justificativa", "Justificativa expressa"),),
        (
            "Comunica-se a prorrogação, por mais 10 (dez) dias, do prazo de resposta à solicitação de protocolo {protocolo}.",
            "A prorrogação justifica-se pelo seguinte: {justificativa}",
            "O fundamento é o art. 11, § 2º, da Lei nº 12.527, de 18 de novembro de 2011, aplicável por força do art. 23, § 3º, da LGPD.",
            "O novo prazo de resposta encerra-se em {novo_prazo}.",
        ),
        destinatario="titular", travas=_trava_prorrogacao,
    ),
    # ------------------------------------------------------------------ Inventário
    Modelo(
        "ripd", "Relatório de impacto à proteção de dados pessoais", "operacao",
        "Conteúdo mínimo do art. 38, parágrafo único. Parte do texto vem do inventário.",
        (
            Campo("contexto", "Descrição do processo de tratamento"),
            Campo("metodologia_coleta", "Metodologia utilizada para a coleta"),
            Campo("metodologia_seguranca", "Metodologia utilizada para a garantia da segurança das informações"),
            Campo("necessidade", "Análise de necessidade e proporcionalidade"),
            Campo("riscos", "Riscos às liberdades civis e aos direitos fundamentais"),
            Campo("probabilidade", "Probabilidade", "escolha", opcoes=(("baixa", "Baixa"), ("média", "Média"), ("alta", "Alta"))),
            Campo("impacto", "Impacto", "escolha", opcoes=(("baixo", "Baixo"), ("médio", "Médio"), ("alto", "Alto"))),
            Campo("salvaguardas", "Medidas, salvaguardas e mecanismos de mitigação"),
            Campo("residual", "Risco residual", "escolha", opcoes=(("baixo", "Baixo"), ("médio", "Médio"), ("alto", "Alto"))),
            Campo("plano", "Responsáveis e prazos das medidas pendentes"),
        ),
        (
            "Este relatório refere-se à operação “{op_nome}”, da unidade {op_unidade}.",
            "A decisão sobre o tratamento compete a {op_gestor}, e o encarregado prestou assistência na elaboração deste relatório.",
            "O tratamento tem a seguinte finalidade: {op_finalidade}",
            "O processo de tratamento assim se descreve: {contexto}",
            "São tratados os seguintes tipos de dados: {op_dados}",
            "O tratamento fundamenta-se em: {op_bases}",
            "A coleta observa a seguinte metodologia: {metodologia_coleta}",
            "A segurança das informações é garantida pela seguinte metodologia: {metodologia_seguranca}",
            "Quanto à necessidade e à proporcionalidade, verificou-se: {necessidade}",
            "Foram identificados os seguintes riscos: {riscos}",
            "A probabilidade foi classificada como {probabilidade} e o impacto, como {impacto}.",
            "Para mitigá-los, adotam-se as seguintes medidas e salvaguardas: {salvaguardas}",
            "Após as medidas, o risco residual foi classificado como {residual}.",
            "As medidas pendentes observarão o seguinte plano: {plano}",
        ),
        desfecho=False,
        travas=lambda d, o: ["Risco residual alto impede a emissão: reforce as medidas ou reveja a operação."] if d.get("residual") == "alto" else [],
    ),
    Modelo(
        "aviso_privacidade", "Aviso de privacidade da operação", "operacao",
        "Informações do art. 9º, prontas para afixar ou publicar.",
        (Campo("canal", "Canal para exercer direitos", ajuda="Ex.: endereço do portal do titular."),),
        (
            "A {instituicao}, na condição de controladora, trata dados pessoais na operação “{op_nome}”.",
            "O tratamento tem a seguinte finalidade: {op_finalidade}",
            "São tratados os seguintes dados: {op_dados}",
            "O tratamento fundamenta-se em: {op_bases}",
            "Quanto ao uso compartilhado: {op_compartilhamento}",
            "Quanto à duração do tratamento: {op_retencao}",
            "A pessoa titular pode exercer os direitos do art. 18 da LGPD, entre eles confirmação, acesso, correção, eliminação e "
            "informação sobre compartilhamento, pelo seguinte canal: {canal}",
            "O encarregado pelo tratamento de dados pessoais é {encarregado}, com contato em {encarregado_email}.",
        ),
        desfecho=False,
    ),
    Modelo(
        "termo_consentimento", "Termo de consentimento", "operacao",
        "Só para operação fundada em consentimento. É emitido para coleta da manifestação do titular.",
        (
            Campo("consequencia", "Consequências de não consentir"),
            Campo("revogar", "Como revogar o consentimento", ajuda="O procedimento deve ser gratuito e facilitado (art. 8º, § 5º)."),
        ),
        (
            "Este termo refere-se exclusivamente à operação “{op_nome}”, realizada pela {instituicao}.",
            "O consentimento destina-se à seguinte finalidade: {op_finalidade}",
            "Serão tratados os seguintes dados: {op_dados}",
            "Quanto ao uso compartilhado: {op_compartilhamento}",
            "Quanto à duração do tratamento: {op_retencao}",
            "O consentimento é livre e pode ser negado, com as seguintes consequências: {consequencia}",
            "O consentimento pode ser revogado a qualquer momento, do seguinte modo: {revogar}",
            "Declaro que li as informações acima e consinto com o tratamento dos meus dados pessoais para a finalidade descrita.",
            "Nome da pessoa titular ou do responsável legal: ______________________________________________",
            "Data: ____/____/________     Assinatura: ______________________________________________",
        ),
        desfecho=False,
        travas=lambda d, o: [] if "I" in (o.base_art7, o.base_art11) else [
            "A operação não se fundamenta no consentimento. Colher consentimento onde ele não é a base induz o titular a erro."],
    ),
    # ------------------------------------------------------------------ Incidentes
    Modelo(
        "incidente_anpd", "Comunicação de incidente à ANPD", "incidente",
        "Reúne o conteúdo do art. 6º, § 2º, do regulamento (Res. CD/ANPD 15/2024). O envio é feito no formulário eletrônico da ANPD.",
        (Campo("complemento", "Informações complementares", obrigatorio=False),),
        (
            "A {instituicao} comunica à Agência Nacional de Proteção de Dados a ocorrência de incidente de segurança que pode "
            "acarretar risco ou dano relevante aos titulares, nos termos do art. 48 da LGPD.",
            "A instituição soube em {inc_ciencia} que o incidente afetou dados pessoais.",
            "Quanto à data da ocorrência: {inc_ocorrido}",
            "O incidente assim se descreve: {inc_descricao}",
            "Foram afetados dados pessoais da seguinte natureza e categoria: {inc_natureza}",
            "Quanto ao número de titulares afetados: {inc_titulares}",
            "O total de titulares cujos dados são tratados nas atividades afetadas é o seguinte: {inc_total}",
            (_tem("inc_operador"), "O operador envolvido é o seguinte: {inc_operador}"),
            "Os dados contavam com as seguintes medidas técnicas e de segurança: {inc_previas}",
            "O incidente apresenta os seguintes riscos: {inc_riscos}",
            (_tem("inc_demora"), "A comunicação não ocorreu no prazo pelos seguintes motivos: {inc_demora}"),
            "Para reverter ou mitigar os efeitos, foram ou serão adotadas as seguintes medidas: {inc_adotadas}",
            (_tem("complemento"), "Acrescenta-se: {complemento}"),
            "O contato para esta comunicação é o encarregado, {encarregado}, em {encarregado_email}.",
        ),
        travas=_trava_incidente,
    ),
    Modelo(
        "incidente_titular", "Comunicação de incidente aos titulares", "incidente", "Linguagem simples e envio direto e individualizado, sempre que possível (Res. CD/ANPD 15/2024, Anexo, art. 9º, § 1º).",
        (
            Campo("resumo", "O que aconteceu, em linguagem simples", ajuda="Não exponha detalhe que facilite novo ataque."),
            Campo("orientacao", "O que a pessoa pode fazer para se proteger"),
        ),
        (
            "A {instituicao} informa que ocorreu um incidente de segurança que pode ter envolvido os seus dados pessoais.",
            "O que aconteceu: {resumo}",
            "Quando soubemos: {inc_ciencia}",
            "Dados que podem ter sido afetados: {inc_natureza}",
            "Riscos possíveis: {inc_riscos}",
            "Proteções que já existiam: {inc_previas}",
            (_tem("inc_demora"), "Por que não avisamos antes: {inc_demora}"),
            "O que estamos fazendo: {inc_adotadas}",
            "O que você pode fazer: {orientacao}",
            "Em caso de dúvida, procure o encarregado, {encarregado}, em {encarregado_email}.",
        ),
        travas=_trava_incidente,
    ),
    # ------------------------------------------------------------------ Avulsos
    Modelo(
        "orientacao", "Orientação do encarregado a unidade", "avulso",
        "Orientação sobre práticas de proteção de dados (art. 41, § 2º, III).",
        (
            Campo("destino", "Destinatário", "texto"),
            Campo("cargo", "Cargo ou unidade", "texto"),
            Campo("situacao", "Situação verificada"),
            Campo("fundamento", "Fundamento", ajuda="Cite apenas dispositivo que você tenha lido na íntegra."),
            Campo("orientacao", "Orientação específica ao caso"),
            Campo("prazo", "Data para retorno", "data"),
        ),
        (
            "Verificou-se a seguinte situação: {situacao}",
            "Sobre a matéria, aplica-se: {fundamento}",
            "Diante disso, orienta-se: {orientacao}",
            "Solicita-se retorno sobre as providências adotadas até {prazo}.",
        ),
        destinatario="campo",
    ),
]

POR_CHAVE = {m.chave: m for m in CATALOGO}


def disponiveis(contexto, obj=None):
    modelos = [m for m in CATALOGO if m.contexto == contexto]
    if contexto == "solicitacao" and obj is not None:
        modelos = [m for m in modelos if not m.direitos or obj.direito in m.direitos]
    return modelos


def preencher(doc):
    """Valores iniciais tirados das respostas das unidades, para ninguém redigitar o que já foi informado."""
    s = doc.solicitacao
    if not s:
        return {}
    consultas = [c for d in s.diligencias.exclude(respondida_em=None).prefetch_related("consultas") for c in d.consultas.all()]
    if not consultas:
        return {}

    def juntar(textos):
        return "; ".join(dict.fromkeys(p for t in textos for p in t.split("; ") if p))

    achados = [c for c in consultas if c.localizou]
    locais, dados = juntar(c.local for c in consultas), juntar(c.dados for c in achados)
    valores = {"existe": "SIM" if achados else "NAO", "locais": locais, "dados": dados, "alcance": dados, "corrigidos": dados, "sistema": juntar(c.local for c in achados)}
    if doc.modelo == "resposta_negativa":
        valores.pop("alcance")
    nomes = {c.nome for c in POR_CHAVE[doc.modelo].campos}
    return {k: v for k, v in valores.items() if v and k in nomes}
