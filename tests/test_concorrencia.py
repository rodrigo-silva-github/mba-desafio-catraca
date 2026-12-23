"""F4-C4 / R07 — A rajada de compras simultâneas.

Este é o arquivo que o gate de R07 roda. Ele prova, contra o ambiente de verdade
(HTTP + banco), que **30 compras simultâneas num evento de lotação 5 produzem
exatamente 5 compras** — nem uma a mais. É o bug que derrubou a primeira tentativa
do produto (112 ingressos para 100 lugares).

A garantia é o `SELECT ... FOR UPDATE` na linha do evento dentro da mesma transação
que conta e insere (ADR 0002). Se o lock estiver errado, este teste falha.

Como o callback do gateway é lidado: a rajada usa o cartão `0001` (aprova), então
qualquer resposta que chegue durante a rajada move `pending -> confirmed` — os dois
status OCUPAM vaga (R05). Uma aprovação nunca libera a vaga, então a contagem de
vagas ocupadas não cai no meio da rajada. Além disso, a asserção de bancada conta
**linhas criadas** (`count(*)`), que a mudança de status não altera. Com um cartão que
recusa, uma recusa poderia liberar a vaga no meio da rajada e permitiria uma compra
extra — usar `0001` elimina essa fonte de instabilidade sem enfraquecer a prova.
"""

from __future__ import annotations

import concurrent.futures
import uuid

import httpx
import pytest

from apoio import (
    CARTAO_APROVA_RAPIDO,
    ORGANIZADOR_A,
    PARTICIPANTE,
    criar_e_publicar,
    entrar,
)

# Três rodadas, cada uma num evento NOVO (rodar uma vez não prova nada — ADR 0002).
RODADAS = 3
COMPRAS_SIMULTANEAS = 30
LOTACAO = 5
SUCESSOS_ESPERADOS = LOTACAO
RECUSAS_ESPERADAS = COMPRAS_SIMULTANEAS - LOTACAO


def _cliente(base_url: str) -> httpx.Client:
    return httpx.Client(base_url=base_url, follow_redirects=False, timeout=60.0)


def _comprar_uma(base_url: str, evento_id: str, cookie: str, cartao: str) -> httpx.Response:
    """Uma compra, em thread própria: cliente HTTP próprio, sessão via cabeçalho.

    O cabeçalho `Cookie` é o mesmo em todas as threads (um participante logado
    basta); cada requisição é uma compra independente.
    """
    cliente = _cliente(base_url)
    try:
        return cliente.post(
            f"/eventos/{evento_id}/compras",
            data={"cartao": cartao},
            headers={"Cookie": f"catraca_sessao={cookie}"},
        )
    finally:
        cliente.close()


def _disparar_rajada(base_url: str, evento_id: str, cookie: str) -> list[httpx.Response]:
    """30 compras ao mesmo tempo, de verdade (`ThreadPoolExecutor`)."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=COMPRAS_SIMULTANEAS) as executor:
        futuros = [
            executor.submit(_comprar_uma, base_url, evento_id, cookie, CARTAO_APROVA_RAPIDO)
            for _ in range(COMPRAS_SIMULTANEAS)
        ]
        return [futuro.result(timeout=120) for futuro in futuros]


def _ocupadas(banco, evento_id: str) -> int:
    return banco.um(
        "select count(*) as n from ingressos"
        " where evento_id = %s and status in ('pending', 'confirmed')",
        (evento_id,),
    )["n"]


def _criadas(banco, evento_id: str) -> int:
    return banco.um(
        "select count(*) as n from ingressos where evento_id = %s",
        (evento_id,),
    )["n"]


@pytest.mark.rajada
def test_f4_c4_rajada_de_30_compras_para_5_vagas(base_url: str, banco) -> None:
    """30 compras simultâneas, 3 rodadas em eventos novos: 5 sucessos e 25 recusas.

    Afirma, por rodada: exatamente `5` ingressos criados no banco, `5` vagas
    ocupadas, `5` respostas de sucesso, `25` recusas e nenhuma resposta 5xx.
    """
    with _cliente(base_url) as organizador, _cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        entrar(participante, *PARTICIPANTE)
        cookie = participante.cookies.get("catraca_sessao")
        assert cookie, "o participante precisa estar logado para a rajada"

        for rodada in range(1, RODADAS + 1):
            evento = criar_e_publicar(
                organizador,
                nome=f"Carga F4C4 r{rodada} {uuid.uuid4().hex[:6]}",
                lotacao=LOTACAO,
                preco="10,00",
            )

            respostas = _disparar_rajada(base_url, evento, cookie)
            status = [resposta.status_code for resposta in respostas]

            # Nenhuma resposta 5xx: a rajada não pode derrubar o produto.
            assert not [s for s in status if s >= 500], f"rodada {rodada}: 5xx em {status}"

            sucessos = [
                r
                for r in respostas
                if r.status_code == 303
                and r.headers.get("location", "").startswith("/meus-ingressos")
            ]
            recusas = [r for r in respostas if r.status_code == 409]

            assert len(respostas) == COMPRAS_SIMULTANEAS, f"rodada {rodada}"
            assert len(sucessos) == SUCESSOS_ESPERADOS, (
                f"rodada {rodada}: {len(sucessos)} sucessos (status {sorted(set(status))})"
            )
            assert len(recusas) == RECUSAS_ESPERADAS, (
                f"rodada {rodada}: {len(recusas)} recusas (status {sorted(set(status))})"
            )

            # O banco é a prova final: nunca mais que a lotação.
            assert _criadas(banco, evento) == SUCESSOS_ESPERADOS, (
                f"rodada {rodada}: ingressos criados != {SUCESSOS_ESPERADOS}"
            )
            assert _ocupadas(banco, evento) == SUCESSOS_ESPERADOS, (
                f"rodada {rodada}: vagas ocupadas != {SUCESSOS_ESPERADOS}"
            )
