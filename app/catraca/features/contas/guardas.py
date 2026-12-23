"""F2 — Guardas de autorização (R13).

Estas quatro funções são o que a área de organizador usa para não vazar dado de um
organizador para outro — inclusive pelo endereço direto (R13). F2 é dona delas; F1,
F6, F7 e F8 apenas as consomem.
"""

from __future__ import annotations

from fastapi import Request

from ...dominio.erros import NaoImplementado
from ...dominio.modelos import Evento, Usuario

from . import servico


def exigir_participante(request: Request) -> Usuario:
    """Devolve o participante da sessão.

    Sem sessão -> `NaoAutenticado` (a resposta leva ao login).
    Sessão de organizador -> `AcessoNegado` (organizador não é participante).
    """
    raise NaoImplementado("F2: exigir_participante")


def exigir_organizador(request: Request) -> Usuario:
    """Devolve o organizador da sessão.

    Sem sessão -> `NaoAutenticado`; com sessão de participante -> `AcessoNegado`.
    """
    raise NaoImplementado("F2: exigir_organizador")


def exigir_evento_do_organizador(conn, evento_id: str, organizador_id: str) -> Evento:
    """O evento, SE ele for deste organizador.

    Evento inexistente -> `NaoEncontrado`. Evento de outro organizador -> também
    `NaoEncontrado`: a recusa não pode revelar nem o nome do evento (R13). É esta
    função que garante que abrir a URL de gestão de um evento alheio não mostra nada.
    """
    raise NaoImplementado("F2: exigir_evento_do_organizador")


def usuario_da_sessao(request: Request) -> Usuario | None:
    """Atalho para o usuário já carregado pelo middleware (`request.state.usuario`)."""
    return getattr(request.state, "usuario", None) or servico.usuario_atual(request)
