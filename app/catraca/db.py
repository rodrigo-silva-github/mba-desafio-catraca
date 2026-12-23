"""Acesso ao banco: um pool, uma transação por unidade de trabalho, migrações na subida.

A regra que interessa para R07 está no formato da transação: `with conexao() as conn`
abre UMA transação e só a fecha (commit) ao sair do bloco. É dentro desse bloco que a
compra trava a linha do evento (`SELECT ... FOR UPDATE`), e é o que serializa compras
simultâneas do mesmo evento. Ver ADR 0002.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import CONFIG

log = logging.getLogger("catraca.db")

PASTA_DE_MIGRACOES = Path(__file__).parent / "migracoes"

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        novo = ConnectionPool(
            CONFIG.database_url,
            min_size=1,
            max_size=16,
            kwargs={"row_factory": dict_row},
            open=False,
        )
        novo.open(wait=True, timeout=CONFIG.segundos_de_espera_do_banco)
        _pool = novo
    return _pool



@contextmanager
def conexao() -> Iterator[Connection]:
    """Abre uma transação. Commita ao sair sem exceção; desfaz se houver exceção."""
    with pool().connection() as conn:
        yield conn


def migrar() -> list[str]:
    """Aplica, em ordem, os arquivos .sql de `migracoes/` que ainda não rodaram."""
    aplicadas: list[str] = []
    with conexao() as conn:
        conn.execute(
            """
            create table if not exists migracoes (
                nome        text primary key,
                aplicada_em timestamptz not null default now()
            )
            """
        )
        ja = {linha["nome"] for linha in conn.execute("select nome from migracoes").fetchall()}
        for arquivo in sorted(PASTA_DE_MIGRACOES.glob("*.sql")):
            if arquivo.name in ja:
                continue
            conn.execute(arquivo.read_text(encoding="utf-8"))
            conn.execute("insert into migracoes (nome) values (%s)", (arquivo.name,))
            aplicadas.append(arquivo.name)
    if aplicadas:
        log.info("migrações aplicadas: %s", ", ".join(aplicadas))
    return aplicadas
