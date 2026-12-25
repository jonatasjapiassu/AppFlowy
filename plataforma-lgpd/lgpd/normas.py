"""Normas que a plataforma aplica e a data em que o texto foi conferido na fonte oficial.

A norma muda sem avisar o programa. Por isso o encarregado registra cada nova conferência na tela, e a plataforma alerta quando ela vence.
"""
from dataclasses import dataclass
from datetime import date

VALIDADE_DIAS = 180
_P = "https://www.planalto.gov.br/ccivil_03/"


@dataclass(frozen=True)
class Norma:
    chave: str
    nome: str
    aplica: str
    url: str
    conferida_em: date = date(2026, 12, 25)
    situacao: str = "Vigente"


NORMAS = [
    Norma("lgpd", "Lei nº 13.709/2018 (LGPD)", "Direitos do titular, hipóteses legais, registro de operações, encarregado e incidentes", _P + "_ato2015-2018/2018/lei/l13709.htm"),
    Norma("lai", "Lei nº 12.527/2011 (LAI)", "Prazo de 20 dias, com mais 10 por justificativa expressa, nos direitos sem prazo próprio na LGPD", _P + "_ato2011-2014/2011/lei/l12527.htm"),
    Norma("habeas", "Lei nº 9.507/1997 (habeas data)", "Prazo de 10 dias para a correção", _P + "leis/l9507.htm"),
    Norma("processo", "Lei nº 9.784/1999 (processo administrativo)", "Contagem dos prazos", _P + "leis/l9784.htm"),
    Norma("incidentes", "Resolução CD/ANPD nº 15/2024", "Critérios, prazos e conteúdo da comunicação de incidentes", "https://www.in.gov.br/en/web/dou/-/resolucao-cd/anpd-n-15-de-24-de-abril-de-2024-556243024"),
    Norma("encarregado", "Resolução CD/ANPD nº 18/2024", "Indicação, substituição, divulgação e atuação do encarregado", "https://www.in.gov.br/en/web/dou/-/resolucao-cd/anpd-n-18-de-16-de-julho-de-2024-572632074"),
    Norma("assinatura", "Lei nº 14.063/2020 e Decreto nº 10.543/2020", "Assinatura eletrônica simples nos documentos", _P + "_ato2019-2022/2020/lei/l14063.htm"),
    Norma("titulares", "Regulamento da ANPD sobre direitos dos titulares", "Nenhuma regra ainda. Quando sair, pode mudar os prazos de resposta: reveja o arquivo de prazos",
          "https://www.gov.br/anpd/pt-br/assuntos/regulacao/agenda-regulatoria-1", situacao="Ainda não publicado"),
]
POR_CHAVE = {n.chave: n for n in NORMAS}
