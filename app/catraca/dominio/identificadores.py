"""Geração de identificadores e códigos. Congelado: todos os IDs são strings."""

from __future__ import annotations

import secrets

# Alfabeto sem caracteres que se confundem no papel (0/O, 1/I/L).
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _sorteio(tamanho: int) -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(tamanho))


def novo_evento_id() -> str:
    """Id de evento, no formato evt_xxxxxx (R: os IDs são strings, formato livre)."""
    return f"evt_{_sorteio(6).lower()}"


def novo_ingresso_id() -> str:
    """Id de ingresso, no formato tkt_xxxxxx."""
    return f"tkt_{_sorteio(6).lower()}"


def novo_codigo() -> str:
    """Código de ingresso usado no check-in (R09): 8 caracteres, único no banco."""
    from ..config import CONFIG

    return _sorteio(CONFIG.tamanho_do_codigo)


def novo_token_de_sessao() -> str:
    return secrets.token_urlsafe(32)
