"""F6 — Rota do check-in na página de gestão."""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from urllib.parse import quote_plus

from ... import db
from ..contas import guardas
from . import servico

roteador = APIRouter()


@roteador.post("/organizador/eventos/{evento_id}/check-in")
def fazer_check_in(request: Request, evento_id: str, codigo: str = Form("")):
    """Informa o código de um ingresso e devolve a mensagem de R10.

    A mensagem volta pela própria página de gestão, no parâmetro `checkin`
    (`/organizador/eventos/{id}?checkin=<mensagem>`): é o pedaço de contrato que F1 e
    F6 compartilham e que o avaliador lê na tela.

    A guarda de organizador e o recorte do evento próprio (R13) vêm de F2.
    """
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        guardas.exigir_evento_do_organizador(conn, evento_id, organizador.id)
        mensagem = servico.registrar_check_in(conn, evento_id, codigo)
    # A codificação do parâmetro precisa manter o `Location` uma URL VÁLIDA, senão o
    # cliente que segue o redirect (curl -L, navegador) trunca a URL no primeiro espaço
    # e a mensagem chega mutilada. `quote_plus` é a forma canônica de query (espaço vira
    # `+`, não-ASCII vira percent-encoding); F1 lê com `request.query_params.get`.
    return RedirectResponse(
        f"/organizador/eventos/{evento_id}?checkin={quote_plus(mensagem)}",
        status_code=303,
    )
