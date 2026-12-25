"""Prazos de atendimento ao titular.

Contagem (Lei 9.784/1999, art. 66): exclui o dia do começo, inclui o do vencimento, corre de modo
contínuo e, se vencer em dia sem expediente, prorroga para o primeiro dia útil seguinte.

Duração:
- confirmação e acesso: 15 dias (LGPD, art. 19, II), sem prorrogação prevista no dispositivo. O art. 23,
  § 3º, remete o Poder Público à legislação específica; os 15 dias cabem também no prazo da LAI;
- correção: 10 dias (Lei 9.507/1997, art. 4º, § 1º, por remissão da LGPD, art. 23, § 3º);
- demais direitos: 20 dias, prorrogáveis por mais 10 com justificativa expressa e ciência do
  requerente (Lei 12.527/2011, art. 11, §§ 1º e 2º, por remissão da LGPD, art. 23, § 3º);
- incidente com risco relevante: 3 dias úteis do conhecimento de que dados pessoais foram afetados
  (Resolução CD/ANPD 15/2024, Anexo, arts. 6º e 9º).
"""
from datetime import date, timedelta

from django.conf import settings
from django.utils import timezone

PRORROGACAO_DIAS = 10
_DIAS = {"CONFIRMACAO": 15, "ACESSO": 15, "CORRECAO": 10}
_PADRAO = 20
_FUNDAMENTO = {"CONFIRMACAO": "LGPD, art. 19, II", "ACESSO": "LGPD, art. 19, II", "CORRECAO": "Lei nº 9.507/1997, art. 4º, § 1º"}
# Se a ANPD fixar outros prazos, mude aqui: telas, avisos, travas e documentos acompanham.


# Feriados nacionais de data fixa. Pontos facultativos, feriados móveis e locais vão em FERIADOS, no .env.
_NACIONAIS = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)}


def dia_util(dia: date) -> bool:
    return dia.weekday() < 5 and (dia.month, dia.day) not in _NACIONAIS and dia.isoformat() not in settings.FERIADOS


def vencimento(inicio: date, dias: int) -> date:
    fim = inicio + timedelta(days=dias)
    while not dia_util(fim):
        fim += timedelta(days=1)
    return fim


def somar_dias_uteis(inicio: date, dias: int) -> date:
    fim = inicio
    while dias:
        fim += timedelta(days=1)
        if dia_util(fim):
            dias -= 1
    return fim


def dias_do_direito(direito: str) -> int:
    return _DIAS.get(direito, _PADRAO)


def explicacao(direito: str) -> str:
    """Prazo e possibilidade de prorrogação, em linguagem para o titular."""
    base = _FUNDAMENTO.get(direito, "Lei nº 12.527/2011, art. 11, § 1º")
    texto = f"Até {dias_do_direito(direito)} dias, contados do registro ({base}). Se o último dia não for útil, vale o dia útil seguinte."
    if admite_prorrogacao(direito):
        return texto + f" Pode ser prorrogado uma vez, por mais {PRORROGACAO_DIAS} dias, com justificativa comunicada a você (art. 11, § 2º)."
    return texto + " Este prazo não é prorrogado."


def prazo_solicitacao(direito: str, inicio: date) -> date:
    return vencimento(inicio, dias_do_direito(direito))


def admite_prorrogacao(direito: str) -> bool:
    return direito not in _DIAS


def prazo_prorrogado(inicio: date, direito: str) -> date:
    return vencimento(inicio, dias_do_direito(direito) + PRORROGACAO_DIAS)


def prazo_incidente(ciencia) -> date:
    return somar_dias_uteis(timezone.localdate(ciencia), 3)


def relogios_incidente(i):
    """Prazos da Resolução CD/ANPD 15/2024, Anexo: (o que fazer, até quando, feito em)."""
    inicial = prazo_incidente(i.ciencia_em)
    linhas = [
        ("Comunicar a ANPD (art. 6º)", inicial, i.comunicado_anpd_em),
        ("Comunicar os titulares (art. 9º)", inicial, i.comunicado_titulares_em),
        ("Enviar à ANPD a declaração de que os titulares foram comunicados (art. 9º, § 4º)", somar_dias_uteis(inicial, 3), i.declaracao_anpd_em),
    ]
    if i.comunicado_anpd_em:
        linhas.append(("Complementar as informações à ANPD, se faltou alguma (art. 6º, § 3º)",
                       somar_dias_uteis(timezone.localdate(i.comunicado_anpd_em), 20), i.complemento_anpd_em))
    if i.comunicacao_publica and i.comunicado_titulares_em:
        d = timezone.localdate(i.comunicado_titulares_em)
        mes, ano = (d.month + 2) % 12 + 1, d.year + (d.month + 2) // 12
        linhas.append(("Manter a divulgação pública, no mínimo (art. 9º, § 3º)", date(ano, mes, min(d.day, 28)) + timedelta(days=max(0, d.day - 28)), None))
    return linhas
