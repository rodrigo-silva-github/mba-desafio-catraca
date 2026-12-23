"""F1 — Eventos: criação, edição, publicação e listagem (R01–R04)."""

from . import rotas, servico

roteador = rotas.roteador

__all__ = ["roteador", "servico", "rotas"]
