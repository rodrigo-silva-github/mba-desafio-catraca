"""F7 — Cancelamento: irreversível, em massa e à prova de resposta tardia (R11).

A única função de escrita desta feature é `cancelar_evento`. Ela faz, numa transação
só (a do chamador), o que R11 exige em conjunto:

* o evento vira `cancelled` (e nunca mais sai disso);
* os ingressos `confirmed` viram `refunded` e os `pending` viram `cancelled`;
* nada mais muda — `declined` continua `declined` e `cancelled`/`refunded` não são
  reescritos (é por isso que repetir o cancelamento não estorna duas vezes).

A blindagem contra a resposta tardia do gateway NÃO mora aqui: quem só transiciona o
que está `pending` é `pagamentos.webhook.aplicar_resultado` (F3). Como depois do
cancelamento não sobra nenhum `pending` deste evento, a resposta tardia não acha o que
mudar (R11, E13/X13).
"""

from __future__ import annotations

from ...dominio.erros import ErroDeValidacao, NaoEncontrado
from ...dominio.estados import (
    EVENTO_CANCELADO,
    EVENTO_PUBLICADO,
    INGRESSO_CANCELADO,
    INGRESSO_CONFIRMADO,
    INGRESSO_ESTORNADO,
    INGRESSO_PENDENTE,
)
from ...dominio.modelos import Evento


def cancelar_evento(conn, evento_id: str, organizador_id: str) -> Evento:
    """Cancela um evento publicado e transiciona os ingressos, tudo numa transação.

    Obrigações:

    * só evento `published` pode ser cancelado — cancelar `draft` (ou de novo) é
      recusado com `ErroDeValidacao`;
    * o evento tem de ser DESTE organizador (R13);
    * trava a linha do evento (`select ... for update`) antes de mexer: é a mesma
      trava que a compra usa (ADR 0002), então cancelar e comprar não se cruzam —
      nem nasce ingresso pendente num evento que acabou de ser cancelado;
    * transição em massa, imediata: `confirmed -> refunded` e `pending -> cancelled`.
      Nada mais muda: `declined` continua `declined` e `refunded` continua `refunded`
      (é por isso que a repetição do cancelamento não estorna duas vezes);
    * o evento vira `cancelled` com `cancelado_em` preenchido e nunca mais é editado
      nem republicado — o cancelamento é irreversível.

    Quem impede a resposta tardia do gateway de ressuscitar um ingresso é
    `pagamentos.webhook.aplicar_resultado`, que só transiciona o que está `pending`;
    depois do cancelamento não sobra nenhum `pending` deste evento.
    """
    # Import tardio: a leitura de F7 -> F1 fecha o ciclo entre as duas features.
    from ..eventos.servico import linha_para_evento

    # 1. A TRAVA na linha do evento. É a MESMA trava de `abrir_compra` (ADR 0002):
    #    uma compra que chegue na mesma janela ou entra antes (e é transicionada
    #    abaixo) ou espera a trava, lê o evento já `cancelled` e é recusada — nunca
    #    nasce um `pending` depois da transição.
    linha = conn.execute(
        "select * from eventos where id = %s for update",
        (evento_id,),
    ).fetchone()

    # 2. Cinto de segurança de R13: inexistente ou de outro organizador -> NaoEncontrado.
    #    A rota já confere a posse (`exigir_evento_do_organizador`) antes de chamar;
    #    manter aqui impede que um caminho futuro vaze ou cancele evento alheio.
    if linha is None or linha["organizador_id"] != organizador_id:
        raise NaoEncontrado("Evento não encontrado.")

    evento = linha_para_evento(linha)

    # 3. Só `published` vira `cancelled` (R11/X11). Rascunho e repetição são recusados
    #    sem alterar nada — a transação desfaz a trava ao levantar.
    if evento.status != EVENTO_PUBLICADO:
        if evento.status == EVENTO_CANCELADO:
            raise ErroDeValidacao("O evento já está cancelado.")
        raise ErroDeValidacao("Só um evento publicado pode ser cancelado.")

    # 4. Transição EM MASSA dos ingressos, ainda sob a trava (R11/X12). Só os
    #    `confirmed` e os `pending` mudam; `declined` e os já resolvidos ficam como
    #    estão. As constantes de `dominio.estados` — nunca a string solta.
    conn.execute(
        """
        update ingressos
           set status = %s, atualizado_em = now()
         where evento_id = %s
           and status = %s
        """,
        (INGRESSO_ESTORNADO, evento_id, INGRESSO_CONFIRMADO),
    )
    conn.execute(
        """
        update ingressos
           set status = %s, atualizado_em = now()
         where evento_id = %s
           and status = %s
        """,
        (INGRESSO_CANCELADO, evento_id, INGRESSO_PENDENTE),
    )

    # 5. O evento vira `cancelled` com o instante do cancelamento. `resposta_do_gateway_em`
    #    NÃO é gravado aqui: quem escreve isso é F3.
    atualizado = conn.execute(
        """
        update eventos
           set status = %s, cancelado_em = now(), atualizado_em = now()
         where id = %s
        returning *
        """,
        (EVENTO_CANCELADO, evento_id),
    ).fetchone()

    return linha_para_evento(atualizado)
