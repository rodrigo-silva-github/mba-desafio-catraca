"""F8 — O painel: seis contas, cada uma com uma definição de R12.

A armadilha desta feature é contar a mesma coisa em dois lugares. As definições abaixo
são as do brief, e três delas são contraintuitivas:

* **Confirmados** inclui os que já passaram pelo check-in (check-in não é status);
* **Receita** usa o preço vigente em CADA compra (`ingressos.preco_centavos`), nunca o
  preço atual do evento — mudar o preço não reescreve o passado (R03);
* **Estornados** são `refunded`; eles nunca entram em Confirmados nem em Receita.
"""

from __future__ import annotations

from ...dominio.estados import (
    INGRESSO_CONFIRMADO,
    INGRESSO_ESTORNADO,
    INGRESSO_PENDENTE,
)
from ...dominio.modelos import Evento, Painel

# Uma única passada sobre os ingressos do evento: as cinco contas que dependem só de
# `ingressos` saem desta agregação (a sexta — Vagas disponíveis — é R05 e mora em F4).
# `count(*) filter (...)` conta cada definição sem seis idas ao banco e sem coluna
# contadora (ADR 0002 / PRD §3): tudo é derivado e lido na MESMA transação.
_SQL_CONTAGENS = """
    select
        count(*) filter (where status = %s) as confirmados,
        count(*) filter (where status = %s) as pendentes,
        count(*) filter (where status = %s and check_in_em is not null) as check_ins,
        coalesce(sum(preco_centavos) filter (where status = %s), 0) as receita_centavos,
        count(*) filter (where status = %s) as estornados
      from ingressos
     where evento_id = %s
"""


def calcular_painel(conn, evento: Evento) -> Painel:
    """As seis contas de R12 para um evento.

    | Campo | Definição |
    |---|---|
    | Confirmados | ingressos `confirmed` (inclusive os que já passaram pelo check-in) |
    | Pendentes | ingressos `pending` |
    | Check-ins | ingressos `confirmed` com `check_in_em` preenchido |
    | Vagas disponíveis | conforme R05 — `compra.inventario.vagas_disponiveis` (zero em evento cancelado) |
    | Receita | soma de `preco_centavos` dos ingressos `confirmed`, com o preço de cada compra |
    | Estornados | ingressos `refunded` |

    Nada aqui é guardado em coluna: tudo é contagem e soma sobre `ingressos`, lidas na
    mesma transação. Sem número duplicado, sem contador desatualizado.

    Os status entram como parâmetros (nunca a string solta na query): o vocabulário de
    estado é o de `dominio.estados`, e é ele que o banco recebe (AGENTS, regra 4).
    """
    # A sexta conta NÃO é recalculada aqui: reaproveitar R05 é o que garante o mesmo
    # número da vitrine e da API de parceiros — inclusive o zero em evento cancelado.
    from ..compra.inventario import vagas_disponiveis

    linha = conn.execute(
        _SQL_CONTAGENS,
        (
            INGRESSO_CONFIRMADO,   # confirmados (inclui quem já fez check-in)
            INGRESSO_PENDENTE,     # pendentes
            INGRESSO_CONFIRMADO,   # check-ins: confirmados COM check_in_em
            INGRESSO_CONFIRMADO,   # receita: soma do preço gravado em cada confirmado
            INGRESSO_ESTORNADO,    # estornados
            evento.id,
        ),
    ).fetchone()

    return Painel(
        confirmados=int(linha["confirmados"]),
        pendentes=int(linha["pendentes"]),
        check_ins=int(linha["check_ins"]),
        vagas_disponiveis=int(vagas_disponiveis(conn, evento)),
        receita_centavos=int(linha["receita_centavos"]),
        estornados=int(linha["estornados"]),
    )
