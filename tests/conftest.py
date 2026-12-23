"""Fixtures da suíte. Tudo contra o ambiente de verdade, pela rede do compose."""

from __future__ import annotations

import os
from typing import Any, Iterator

import httpx
import pytest

from apoio import ORGANIZADOR_A, ORGANIZADOR_B, PARTICIPANTE, entrar

BASE = os.environ.get("BASE_URL", "http://app:8000").rstrip("/")
API = os.environ.get("API_URL", BASE).rstrip("/")
CHAVE_DE_PARCEIRO = os.environ.get("PARTNER_API_KEY", "catraca-parceiro-local")
URL_DO_GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:8099").rstrip("/")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://catraca:catraca@db:5432/catraca")


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE


@pytest.fixture(scope="session")
def chave_de_parceiro() -> str:
    return CHAVE_DE_PARCEIRO


@pytest.fixture(scope="session")
def url_do_gateway() -> str:
    return URL_DO_GATEWAY


@pytest.fixture()
def http() -> Iterator[httpx.Client]:
    """Cliente de navegador: guarda cookie de sessão, NÃO segue redirecionamento.

    Sem seguir o redirecionamento de propósito: é assim que os testes leem o
    `Location` e o `?checkin=<mensagem>` que o produto devolve.
    """
    with httpx.Client(base_url=BASE, follow_redirects=False, timeout=30.0) as cliente:
        yield cliente


@pytest.fixture()
def api() -> Iterator[httpx.Client]:
    """Cliente da API de parceiros, já com o cabeçalho X-Api-Key."""
    with httpx.Client(
        base_url=API,
        headers={"X-Api-Key": CHAVE_DE_PARCEIRO},
        follow_redirects=False,
        timeout=30.0,
    ) as cliente:
        yield cliente


@pytest.fixture()
def api_sem_chave() -> Iterator[httpx.Client]:
    with httpx.Client(base_url=API, follow_redirects=False, timeout=30.0) as cliente:
        yield cliente


@pytest.fixture()
def banco() -> Iterator[Any]:
    """Acesso direto ao banco: `banco(sql, params)` consulta, `banco.executar` escreve.

    Existe para conferir o que o HTTP não mostra (contagem real de linhas, transição de
    status) e para montar o cenário de um teste que exercita uma função isolada. Quando
    dá para chegar pelo produto, vá pelo produto: é o caminho que o avaliador percorre.
    """
    import psycopg
    from psycopg.rows import dict_row

    conexao = psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)

    class Acesso:
        def __call__(self, sql: str, parametros: tuple = ()) -> list[dict[str, Any]]:
            return conexao.execute(sql, parametros).fetchall()

        def executar(self, sql: str, parametros: tuple = ()) -> None:
            conexao.execute(sql, parametros)

        def um(self, sql: str, parametros: tuple = ()) -> dict[str, Any]:
            linhas = self(sql, parametros)
            assert linhas, f"nenhuma linha para: {sql}"
            return linhas[0]

    acesso = Acesso()
    try:
        yield acesso
    finally:
        conexao.close()


@pytest.fixture()
def organizador_a(http: httpx.Client) -> httpx.Client:
    entrar(http, *ORGANIZADOR_A)
    return http


@pytest.fixture()
def organizador_b(http: httpx.Client) -> httpx.Client:
    entrar(http, *ORGANIZADOR_B)
    return http


@pytest.fixture()
def participante(http: httpx.Client) -> httpx.Client:
    entrar(http, *PARTICIPANTE)
    return http
