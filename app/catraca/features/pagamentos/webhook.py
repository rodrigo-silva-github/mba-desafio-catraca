"""F3 — Aplicação do resultado do gateway ao ingresso (R08, R11).

Este é o ponto em que a resposta assíncrona entra no produto, por callback HTTP. Duas
propriedades não podem faltar:

* **idempotência** — o mesmo resultado aplicado duas vezes não muda nada depois da
  primeira (o gateway pode repetir, e repetir não pode estornar um ingresso);
* **não ressuscitar ingresso de evento cancelado** — quem passou por `cancelled` ou
  `refunded` fica como está, por mais que o gateway responda depois (R11).
"""

from __future__ import annotations

from ...dominio.estados import INGRESSO_CONFIRMADO, INGRESSO_PENDENTE, INGRESSO_RECUSADO

RESULTADO_APROVADO = "approved"
RESULTADO_RECUSADO = "declined"

# Códigos curtos do que aconteceu, devolvidos para o log e para o teste.
APLICADO = "aplicado"
IGNORADO = "ignorado_status"
NAO_ENCONTRADO = "nao_encontrado"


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

    Só transiciona o que está `pending` (ADR 0003): é isto que torna o callback
    idempotente (a 2ª aplicação vira no-op, F3-C5) e que impede a resposta tardia de
    ressuscitar ingresso já resolvido pelo cancelamento do evento (F3-C6/R11).
    """
    linha = conn.execute(
        """
        select id, status
          from ingressos
         where referencia_pagamento = %s
           for update
        """,
        (referencia,),
    ).fetchone()

    if linha is None:
        return NAO_ENCONTRADO

    ingresso_id = linha["id"]
    novo_status = (
        INGRESSO_CONFIRMADO if resultado == RESULTADO_APROVADO else INGRESSO_RECUSADO
    )

    if linha["status"] == INGRESSO_PENDENTE:
        conn.execute(
            """
            update ingressos
               set status = %s,
                   resposta_do_gateway_em = now(),
                   atualizado_em = now()
             where id = %s
            """,
            (novo_status, ingresso_id),
        )
        return APLICADO

    # Qualquer outro status: não muda; só registra o instante da resposta.
    conn.execute(
        """
        update ingressos
           set resposta_do_gateway_em = now(),
               atualizado_em = now()
         where id = %s
        """,
        (ingresso_id,),
    )
    return IGNORADO
