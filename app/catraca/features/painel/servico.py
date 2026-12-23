"""F8 — O painel: seis contas, cada uma com uma definição de R12.

A armadilha desta feature é contar a mesma coisa em dois lugares. As definições abaixo
são as do brief, e três delas são contraintuitivas:

* **Confirmados** inclui os que já passaram pelo check-in (check-in não é status);
* **Receita** usa o preço vigente em CADA compra (`ingressos.preco_centavos`), nunca o
  preço atual do evento — mudar o preço não reescreve o passado (R03);
* **Estornados** são `refunded`; eles nunca entram em Confirmados nem em Receita.
"""

from __future__ import annotations

from ...dominio.erros import NaoImplementado
from ...dominio.modelos import Evento, Painel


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
    """
    raise NaoImplementado("F8: calcular_painel")
