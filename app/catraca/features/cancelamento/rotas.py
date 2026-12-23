"""F7 — Rota do cancelamento."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from urllib.parse import quote_plus

from ... import db
from ..contas import guardas
from . import servico

roteador = APIRouter()


@roteador.post("/organizador/eventos/{evento_id}/cancelar")
def cancelar(request: Request, evento_id: str):
    """Cancela o evento do organizador logado (R11).

    Guarda de organizador (F2) e posse do evento (R13) antes de tudo. Cancelar um
    evento não publicado é recusado e o evento não muda: a recusa sai como erro do
    produto (o tratador de `main.py` renderiza a página com a mensagem), que é a mesma
    convenção das outras rotas desta página.

    O sucesso volta para a página de gestão com o parágrafo `recado`.
    """
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        evento = guardas.exigir_evento_do_organizador(conn, evento_id, organizador.id)
        servico.cancelar_evento(conn, evento.id, organizador.id)
    return RedirectResponse(
        f"/organizador/eventos/{evento_id}?recado={quote_plus('Evento cancelado')}",
        status_code=303,
    )
