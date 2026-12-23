"""F6 — Check-in: a lista ordenada de R10.

A ordem das perguntas é a regra, não um detalhe de implementação: a PRIMEIRA situação
verdadeira define a mensagem. Inverter duas linhas muda o resultado que o avaliador vê
(ex.: um código de outro evento dentro de um evento cancelado tem de responder
"Ingresso inválido para este evento", não "Evento cancelado").
"""

from __future__ import annotations

from ...dominio.estados import (
    EVENTO_CANCELADO,
    INGRESSO_CONFIRMADO,
    MENSAGEM_CHECKIN_INVALIDO,
    MENSAGEM_CHECKIN_JA_UTILIZADO,
    MENSAGEM_CHECKIN_LIBERADO,
    MENSAGEM_CHECKIN_NAO_CONFIRMADO,
    MENSAGEM_EVENTO_CANCELADO,
)

# Reexportados de `dominio.estados` para que a feature tenha um nome só para cada
# mensagem — e para que o texto exato não seja digitado duas vezes.
MENSAGEM_INVALIDO = MENSAGEM_CHECKIN_INVALIDO
MENSAGEM_CANCELADO = MENSAGEM_EVENTO_CANCELADO
MENSAGEM_NAO_CONFIRMADO = MENSAGEM_CHECKIN_NAO_CONFIRMADO
MENSAGEM_JA_UTILIZADO = MENSAGEM_CHECKIN_JA_UTILIZADO
MENSAGEM_LIBERADO = MENSAGEM_CHECKIN_LIBERADO


def _ingresso_do_evento(conn, evento_id: str, codigo: str):
    """O ingresso do par `(evento_id, codigo)`, ou None se não houver.

    O lookup É por `(evento_id, codigo)`, nunca só por `codigo`: é o que faz um código
    que existe em OUTRO evento cair no ramo 1 (inválido) em vez de ser aceito (R10).
    """
    return conn.execute(
        """
        select id, status, check_in_em
          from ingressos
         where evento_id = %s and codigo = %s
        """,
        (evento_id, codigo),
    ).fetchone()


def registrar_check_in(conn, evento_id: str, codigo: str) -> str:
    """Aplica a lista de R10 e devolve a mensagem exata.

    Ordem, do primeiro ao último:

    1. o código não existe, ou existe mas é de OUTRO evento
       -> "Ingresso inválido para este evento";
    2. o evento está cancelado -> "Evento cancelado";
    3. o ingresso não está `confirmed` -> "Ingresso não confirmado";
    4. o ingresso já passou pelo check-in -> "Ingresso já utilizado";
    5. nenhuma das anteriores -> "Entrada liberada", e o check-in é GRAVADO
       (`check_in_em`), uma única vez.

    Nenhum caminho além do 5 grava qualquer coisa: um código recusado não pode
    consumir o ingresso nem marcar `check_in_em` (R10).
    """
    # A ordem abaixo é a regra de R10. Não reordene.
    from ..eventos import servico as eventos

    codigo = (codigo or "").strip()
    evento = eventos.carregar_evento(conn, evento_id)
    ingresso = _ingresso_do_evento(conn, evento_id, codigo)

    # 1. código inexistente ou de outro evento (o lookup já é por evento).
    if evento is None or ingresso is None:
        return MENSAGEM_INVALIDO

    # 2. evento cancelado.
    if evento.status == EVENTO_CANCELADO:
        return MENSAGEM_CANCELADO

    # 3. ingresso que não está confirmado (pending/declined/cancelled/refunded).
    if ingresso["status"] != INGRESSO_CONFIRMADO:
        return MENSAGEM_NAO_CONFIRMADO

    # 4. ingresso que já passou pelo check-in.
    if ingresso["check_in_em"] is not None:
        return MENSAGEM_JA_UTILIZADO

    # 5. liberado: grava o check-in UMA vez. Duas condições de propósito:
    #
    #    * `check_in_em is null` mantém a idempotência sob duas requisições simultâneas do
    #      mesmo código;
    #    * `status = confirmed` é o que impede a corrida com o cancelamento (R11). O
    #      evento e o ingresso foram lidos acima, mas o cancelamento pode ter commitado
    #      entre a leitura e esta gravação: sem a condição, um ingresso que virou
    #      `refunded` seria marcado como usado e o organizador veria "Entrada liberada"
    #      para um ingresso que o cancelamento já estornou.
    gravado = conn.execute(
        """
        update ingressos
           set check_in_em = now()
         where evento_id = %s and codigo = %s
           and status = %s
           and check_in_em is null
        returning check_in_em
        """,
        (evento_id, codigo, INGRESSO_CONFIRMADO),
    ).fetchone()

    if gravado is None:
        # Alguém chegou antes. Reaplica a lista ordenada de R10 sobre o estado de AGORA
        # para dizer QUAL situação é, em vez de adivinhar: o código pode ter sido usado
        # por outra requisição simultânea, ou estornado pelo cancelamento.
        evento_agora = eventos.carregar_evento(conn, evento_id)
        ingresso_agora = _ingresso_do_evento(conn, evento_id, codigo)
        if evento_agora is None or ingresso_agora is None:
            return MENSAGEM_INVALIDO
        if evento_agora.status == EVENTO_CANCELADO:
            return MENSAGEM_CANCELADO
        if ingresso_agora["status"] != INGRESSO_CONFIRMADO:
            return MENSAGEM_NAO_CONFIRMADO
        return MENSAGEM_JA_UTILIZADO
    return MENSAGEM_LIBERADO
