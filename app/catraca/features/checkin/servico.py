"""F6 — Check-in: a lista ordenada de R10.

A ordem das perguntas é a regra, não um detalhe de implementação: a PRIMEIRA situação
verdadeira define a mensagem. Inverter duas linhas muda o resultado que o avaliador vê
(ex.: um código de outro evento dentro de um evento cancelado tem de responder
"Ingresso inválido para este evento", não "Evento cancelado").
"""

from __future__ import annotations

from ...dominio.erros import NaoImplementado

# Reexportados de `dominio.estados` para que a feature tenha um nome só para cada
# mensagem — e para que o texto exato não seja digitado duas vezes.
MENSAGEM_INVALIDO = "Ingresso inválido para este evento"
MENSAGEM_CANCELADO = "Evento cancelado"
MENSAGEM_NAO_CONFIRMADO = "Ingresso não confirmado"
MENSAGEM_JA_UTILIZADO = "Ingresso já utilizado"
MENSAGEM_LIBERADO = "Entrada liberada"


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
    consumir o ingresso nem marcar `checked_in_at` (R10).
    """
    raise NaoImplementado("F6: registrar_check_in")
