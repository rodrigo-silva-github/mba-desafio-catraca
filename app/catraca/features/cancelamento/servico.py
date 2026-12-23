"""F7 — Cancelamento: irreversível, em massa e à prova de resposta tardia (R11)."""

from __future__ import annotations

from ...dominio.erros import NaoImplementado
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
    raise NaoImplementado("F7: cancelar_evento")
