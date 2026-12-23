"""F3 — Pagamentos: gateway simulado e resposta assíncrona."""

from . import cliente, rotas, webhook

roteador = rotas.roteador

__all__ = ["roteador", "cliente", "webhook", "rotas"]
