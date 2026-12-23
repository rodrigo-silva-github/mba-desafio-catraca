"""F3 — Aplicação do resultado do gateway ao ingresso (R08, R11).

Este é o ponto em que a resposta assíncrona entra no produto, por callback HTTP. Duas
propriedades não podem faltar:

* **idempotência** — o mesmo resultado aplicado duas vezes não muda nada depois da
  primeira (o gateway pode repetir, e repetir não pode estornar um ingresso);
* **não ressuscitar ingresso de evento cancelado** — quem passou por `cancelled` ou
  `refunded` fica como está, por mais que o gateway responda depois (R11).
"""

from __future__ import annotations

from ...dominio.erros import NaoImplementado

RESULTADO_APROVADO = "approved"
RESULTADO_RECUSADO = "declined"


def aplicar_resultado(conn, *, referencia: str, resultado: str) -> str:
    """Aplica `approved`/`declined` ao ingresso de `referencia`.

    Devolve o que aconteceu, em código curto, para o log e para o teste:
    `aplicado` (o ingresso estava `pending` e mudou), `ignorado_status` (não estava
    mais pendente: cancelamento, repetição, ou já respondido) ou `nao_encontrado`.

    Regra de transição, dentro da MESMA transação:

        pending + approved -> confirmed
        pending + declined -> declined   (a vaga é liberada: R08)

    Qualquer outro estado atual do ingresso é preservado. `resposta_do_gateway_em`
    é gravado em qualquer caso em que o ingresso exista.
    """
    raise NaoImplementado("F3: aplicar_resultado")
