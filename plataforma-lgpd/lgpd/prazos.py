"""Prazos de atendimento ao titular.

Contagem (Lei 9.784/1999, art. 66): exclui o dia do começo, inclui o do vencimento, corre de modo
contínuo e, se vencer em dia sem expediente, prorroga para o primeiro dia útil seguinte.

Duração:
- confirmação e acesso: 15 dias (LGPD, art. 19, II), sem prorrogação prevista no dispositivo;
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


def dia_util(dia: date) -> bool:
    return dia.weekday() < 5 and dia.isoformat() not in settings.FERIADOS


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


def prazo_solicitacao(direito: str, inicio: date) -> date:
    return vencimento(inicio, dias_do_direito(direito))


def admite_prorrogacao(direito: str) -> bool:
    return direito not in _DIAS


def prazo_prorrogado(inicio: date, direito: str) -> date:
    return vencimento(inicio, dias_do_direito(direito) + PRORROGACAO_DIAS)


def prazo_incidente(ciencia) -> date:
    return somar_dias_uteis(timezone.localdate(ciencia), 3)
