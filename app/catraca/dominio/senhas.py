"""Hash de senha com a biblioteca padrão (pbkdf2-hmac-sha256).

Não há senha em claro em lugar nenhum: nem no banco, nem em log, nem no README.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

ALGORITMO = "pbkdf2_sha256"
ITERACOES = 240_000


def gerar_hash(senha: str) -> str:
    sal = secrets.token_hex(16)
    resumo = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal.encode("utf-8"), ITERACOES)
    return f"{ALGORITMO}${ITERACOES}${sal}${resumo.hex()}"


def conferir(senha: str, guardado: str) -> bool:
    try:
        algoritmo, iteracoes, sal, esperado = guardado.split("$")
    except ValueError:
        return False
    if algoritmo != ALGORITMO:
        return False
    resumo = hashlib.pbkdf2_hmac(
        "sha256", senha.encode("utf-8"), sal.encode("utf-8"), int(iteracoes)
    )
    return hmac.compare_digest(resumo.hex(), esperado)
