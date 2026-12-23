"""F7 — Rota do cancelamento."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from urllib.parse import quote_plus

from ... import db
from ...dominio.erros import ErroDeValidacao
from ..contas import guardas
from . import servico

roteador = APIRouter()


@roteador.post("/organizador/eventos/{evento_id}/cancelar")
def cancelar(request: Request, evento_id: str):
    """Cancela o evento do organizador logado (R11).

    Guarda de organizador (F2) e posse do evento (R13) antes de tudo; recusa de
    evento não publicado vira mensagem no parâmetro `recado` da página de gestão.
    """
    organizador = guardas.exigir_organizador(request)
    try:
        with db.conexao() as conn:
            evento = guardas.exigir_evento_do_organizador(conn, evento_id, organizador.id)
            servico.cancelar_evento(conn, evento.id, organizador.id)
    except ErroDeValidacao as erro:
        return RedirectResponse(
            f"/organizador/eventos/{evento_id}?recado={quote_plus(str(erro))}",
            status_code=303,
        )
    return RedirectResponse(
        f"/organizador/eventos/{evento_id}?recado={quote_plus('Evento cancelado')}",
        status_code=303,
    )
