"""Travas. Cada função devolve a lista de impedimentos; lista vazia libera o ato."""
from django.utils import timezone

from . import prazos
from .models import Documento, Solicitacao

ART7 = {
    "I": "I - consentimento do titular",
    "II": "II - cumprimento de obrigação legal ou regulatória",
    "III": "III - execução de políticas públicas pela administração pública",
    "IV": "IV - estudos por órgão de pesquisa",
    "V": "V - execução de contrato ou procedimentos preliminares",
    "VI": "VI - exercício regular de direitos em processo",
    "VII": "VII - proteção da vida ou da incolumidade física",
    "VIII": "VIII - tutela da saúde",
    "IX": "IX - legítimo interesse",
    "X": "X - proteção do crédito",
}
ART11 = {
    "I": "I - consentimento específico e destacado",
    "II-a": "II, a - obrigação legal ou regulatória",
    "II-b": "II, b - execução de políticas públicas previstas em leis ou regulamentos",
    "II-c": "II, c - estudos por órgão de pesquisa",
    "II-d": "II, d - exercício regular de direitos",
    "II-e": "II, e - proteção da vida ou da incolumidade física",
    "II-f": "II, f - tutela da saúde",
    "II-g": "II, g - prevenção à fraude e segurança do titular em autenticação",
}
ART26 = {
    "I": "I - execução descentralizada de atividade pública",
    "III": "III - dados acessíveis publicamente",
    "IV": "IV - previsão legal, contrato, convênio ou congênere",
    "V": "V - prevenção de fraudes ou segurança do titular",
}
ART33 = {
    "I": "I - país ou organismo com grau de proteção adequado",
    "II": "II - garantias do controlador (cláusulas, normas globais, selos)",
    "III": "III - cooperação jurídica internacional",
    "IV": "IV - proteção da vida ou da incolumidade física",
    "V": "V - autorização da Agência Nacional",
    "VI": "VI - acordo de cooperação internacional",
    "VII": "VII - política pública ou atribuição legal do serviço público",
    "VIII": "VIII - consentimento específico e em destaque",
    "IX": "IX - hipóteses do art. 7º, II, V e VI",
}
SENSIVEIS = [
    "Origem racial ou étnica", "Convicção religiosa", "Opinião política",
    "Filiação a sindicato ou a organização religiosa, filosófica ou política",
    "Saúde", "Vida sexual", "Dado genético", "Dado biométrico",
]
TITULARES = [
    "Estudantes", "Responsáveis por estudantes", "Servidores", "Aposentados e pensionistas", "Estagiários e bolsistas",
    "Terceirizados", "Candidatos em processos seletivos", "Participantes de pesquisa ou extensão", "Visitantes e público externo",
]
MEDIDAS = [
    "Controle de acesso por perfil", "Autenticação em dois fatores", "Cifra em trânsito", "Cifra em repouso",
    "Registro de acessos", "Cópia de segurança testada", "Pseudonimização", "Termo de confidencialidade",
    "Capacitação da equipe", "Guarda física com acesso restrito",
]
DESTINACAO = {
    "ELIMINACAO": "Eliminação",
    "OBRIGACAO": "Conservação por obrigação legal ou regulatória (art. 16, I)",
    "PESQUISA": "Conservação para estudo por órgão de pesquisa (art. 16, II)",
    "TRANSFERENCIA": "Transferência a terceiro (art. 16, III)",
    "ANONIMIZADO": "Uso exclusivo do controlador, anonimizado (art. 16, IV)",
}


def travas_operacao(o):
    e = []
    for campo in (
        "gestor_responsavel", "finalidade", "previsao_legal", "procedimentos", "sistema", "categorias_titulares", "dados_comuns",
        "justificativa_necessidade", "base_art7", "prazo_retencao", "destinacao", "medidas_seguranca",
    ):
        if not getattr(o, campo):
            e.append(f"Preencha o campo “{o._meta.get_field(campo).verbose_name}”.")
    if o.finalidade and len(o.finalidade.split()) < 5:
        e.append("Descreva a finalidade de modo específico: a lei exige propósito específico e explícito (art. 6º, I).")
    if o.dados_sensiveis and not o.base_art11:
        e.append("Há dados sensíveis: indique a hipótese do art. 11.")
    if o.dados_sensiveis and o.base_art7 in ("IX", "X"):
        e.append("Legítimo interesse e proteção do crédito não figuram no art. 11 e não sustentam o tratamento de dados sensíveis.")
    if o.base_art11 and not o.dados_sensiveis:
        e.append("Foi indicada hipótese do art. 11, mas nenhum dado sensível foi marcado.")
    if o.base_art7 == "IX" and not o.teste_legitimo_interesse:
        e.append("Legítimo interesse exige avaliação da situação concreta e da necessidade estrita dos dados (art. 10).")
    if (o.trata_criancas or o.trata_adolescentes) and not o.melhor_interesse:
        e.append("Demonstre como o tratamento atende ao melhor interesse da criança ou do adolescente (art. 14).")
    if o.trata_criancas and not o.consentimento_responsavel:
        e.append("Informe como se obtém o consentimento do responsável pela criança ou por que ele é dispensado (art. 14, §§ 1º e 3º).")
    if o.compartilha and not o.compartilhado_com:
        e.append("Informe com quem os dados são compartilhados e para qual finalidade (art. 26).")
    if o.destinatario_privado and not o.compartilha:
        e.append("Há destinatário privado: marque também o uso compartilhado.")
    if o.destinatario_privado and not o.hipotese_art26:
        e.append("A transferência a entidade privada é vedada fora das hipóteses do art. 26, § 1º: indique a aplicável.")
    if o.transferencia_internacional and not (o.pais_destino and o.hipotese_art33):
        e.append("Informe o destino e a hipótese do art. 33 para a transferência internacional.")
    if o.exige_ripd and not (
        o.pk and o.documentos.filter(modelo="ripd", status=Documento.Status.ASSINADO).exists()
    ):
        e.append("O perfil de risco desta operação exige, por regra da plataforma, relatório de impacto assinado antes da validação.")
    return e


EFETIVAM_MUDANCA = {"CORRECAO", "ANONIMIZACAO", "ELIMINACAO"}
MODELOS_POR_RESULTADO = {
    "NEGADA": {"resposta_negativa"},
    "ENCAMINHADA": {"resposta_nao_agente"},
    "SEM_IDENTIDADE": {"pedido_identidade"},
}


def travas_conclusao(s, resultado):
    e = []
    assinados = set(s.documentos.filter(status=Documento.Status.ASSINADO).values_list("modelo", flat=True))
    respostas = {m for m in assinados if m.startswith("resposta_")}
    if resultado == Solicitacao.Resultado.SEM_IDENTIDADE:
        if s.identidade_em:
            e.append("A identidade já foi conferida: escolha outro resultado.")
    else:
        if not s.identidade_em:
            e.append("Confira a identidade do titular antes de concluir.")
        if not respostas:
            e.append("Assine ao menos um documento de resposta ao titular.")
    exigidos = MODELOS_POR_RESULTADO.get(resultado)
    if exigidos and not exigidos & assinados:
        e.append("O resultado escolhido exige a minuta correspondente assinada (veja o catálogo de documentos).")
    if resultado in ("ATENDIDA", "PARCIAL") and respostas and respostas <= {"resposta_negativa", "resposta_nao_agente"}:
        e.append("Só há resposta de não atendimento assinada: o resultado não corresponde ao que foi comunicado.")
    if resultado == "PARCIAL" and "resposta_negativa" not in assinados:
        e.append("No atendimento parcial, assine também a resposta com as razões da parte não atendida (art. 18, § 4º, II).")
    if s.diligencias.filter(respondida_em=None).exists():
        e.append("Há diligência sem resposta da unidade.")
    if s.documentos.filter(status=Documento.Status.RASCUNHO).exists():
        e.append("Há documento em rascunho: assine-o ou descarte-o.")
    return e


# Resolução CD/ANPD 15/2024, Anexo, art. 5º
CRITERIOS_INCIDENTE = [
    "Dados pessoais sensíveis", "Dados de crianças, adolescentes ou idosos", "Dados financeiros",
    "Dados de autenticação em sistemas", "Dados protegidos por sigilo legal, judicial ou profissional", "Dados em larga escala",
]


def travas_incidente(i):
    e = []
    for campo in ("natureza_dados", "titulares", "total_titulares", "medidas_previas", "medidas_adotadas", "riscos", "justificativa_risco"):
        if not getattr(i, campo):
            e.append(f"Preencha o campo “{i._meta.get_field(campo).verbose_name}”.")
    if i.risco_relevante is None:
        e.append("Conclua a avaliação do risco.")
    if i.risco_relevante is False and i.afeta_direitos and i.criterios:
        e.append("O incidente reúne os requisitos do art. 5º do regulamento da ANPD (Resolução CD/ANPD nº 15/2024): "
                 "a conclusão pela ausência de risco relevante contradiz o que foi marcado.")
    if i.risco_relevante:
        limite = prazos.prazo_incidente(i.ciencia_em)
        datas = [d for d in (i.comunicado_anpd_em, i.comunicado_titulares_em) if d]
        if any(timezone.localdate(d) > limite for d in datas) and not i.motivo_demora:
            e.append(f"A comunicação passou do prazo ({limite:%d/%m/%Y}): informe os motivos da demora.")
        if i.comunicado_titulares_em and not i.meio_titulares:
            e.append("Informe o meio usado para comunicar os titulares: a ANPD exige declaração com esse dado (art. 9º, § 4º).")
        if not (i.comunicado_anpd_em and i.protocolo_anpd):
            e.append("Risco relevante exige comunicação à ANPD, com data e protocolo (art. 48).")
        if i.comunicado_titulares_em and not i.declaracao_anpd_em:
            e.append("Envie à ANPD a declaração de que os titulares foram comunicados e registre a data (Resolução CD/ANPD nº 15/2024, Anexo, art. 9º, § 4º).")
        if not i.comunicado_titulares_em:
            e.append("Risco relevante exige comunicação aos titulares (art. 48).")
        assinados = set(i.documentos.filter(status=Documento.Status.ASSINADO).values_list("modelo", flat=True))
        if not {"incidente_anpd", "incidente_titular"} <= assinados:
            e.append("Assine as comunicações à ANPD e aos titulares geradas nesta plataforma.")
    return e
