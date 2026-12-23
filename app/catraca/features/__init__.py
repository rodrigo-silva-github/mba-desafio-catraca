"""Uma pasta por feature. Cada uma expõe `roteador` e é dona dos seus arquivos.

A ORDEM desta tupla é a ordem de registro das rotas no FastAPI. `/api/partner` vem
primeiro para que nada do produto capture o prefixo da API de parceiros.
"""

from . import (
    api_parceiros,
    cancelamento,
    checkin,
    compra,
    contas,
    eventos,
    pagamentos,
    painel,
)

ROTEADORES = (
    api_parceiros.roteador,
    contas.roteador,
    eventos.roteador,
    compra.roteador,
    pagamentos.roteador,
    checkin.roteador,
    cancelamento.roteador,
)

__all__ = [
    "api_parceiros",
    "cancelamento",
    "checkin",
    "compra",
    "contas",
    "eventos",
    "pagamentos",
    "painel",
    "ROTEADORES",
]
