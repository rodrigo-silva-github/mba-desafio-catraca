"""F2 — Guardas de autorização (R13).

Estas quatro funções são o que a área de organizador usa para não vazar dado de um
organizador para outro — inclusive pelo endereço direto (R13). F2 é dona delas; F1,
F6, F7 e F8 apenas as consomem.
"""

from __future__ import annotations

from fastapi import Request

from ...dominio.erros import AcessoNegado, NaoAutenticado, NaoEncontrado
from ...dominio.modelos import Evento, Usuario

from . import servico


def exigir_participante(request: Request) -> Usuario:
    """Devolve o participante da sessão.

    Sem sessão -> `NaoAutenticado` (a resposta leva ao login).
    Sessão de organizador -> `AcessoNegado` (organizador não é participante).
    """
    usuario = usuario_da_sessao(request)
    if usuario is None:
        raise NaoAutenticado("Entre para continuar.")
    if not usuario.e_participante:
        raise AcessoNegado("Esta área é do participante.")
    return usuario


def exigir_organizador(request: Request) -> Usuario:
    """Devolve o organizador da sessão.

    Sem sessão -> `NaoAutenticado`; com sessão de participante -> `AcessoNegado`.

    A ordem importa: o papel é decidido ANTES de qualquer leitura de evento, para que
    a recusa nunca dependa (nem vaze) do evento perguntado.
    """
    usuario = usuario_da_sessao(request)
    if usuario is None:
        raise NaoAutenticado("Entre para continuar.")
    if not usuario.e_organizador:
        raise AcessoNegado("Esta área é do organizador.")
    return usuario


def exigir_evento_do_organizador(conn, evento_id: str, organizador_id: str) -> Evento:
    """O evento, SE ele for deste organizador.

    Evento inexistente -> `NaoEncontrado`. Evento de outro organizador -> também
    `NaoEncontrado`: a recusa não pode revelar nem o nome do evento (R13). É esta
    função que garante que abrir a URL de gestão de um evento alheio não mostra nada.

    É a dependência reutilizável de R13: F1, F6, F7 e F8 a consomem em vez de
    reimplementar a checagem de dono.
    """
    # Import tardio: a leitura de F1 -> F2 fecha o ciclo de importação entre as duas
    # features da mesma onda (as duas interfaces estão congeladas no alicerce).
    from ..eventos import servico as eventos

    evento = eventos.carregar_evento(conn, evento_id)
    if evento is None or evento.organizador_id != organizador_id:
        raise NaoEncontrado("Evento não encontrado.")
    return evento


def usuario_da_sessao(request: Request) -> Usuario | None:
    """Atalho para o usuário já carregado pelo middleware (`request.state.usuario`)."""
    return getattr(request.state, "usuario", None) or servico.usuario_atual(request)
