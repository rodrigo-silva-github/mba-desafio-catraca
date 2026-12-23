"""F2 — Contas, sessão e escopo de acesso (R13)."""

from . import guardas, rotas, servico

roteador = rotas.roteador

__all__ = ["roteador", "servico", "guardas", "rotas"]
