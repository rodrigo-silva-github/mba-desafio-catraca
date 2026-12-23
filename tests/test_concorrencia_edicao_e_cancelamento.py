"""Duas corridas que R03 e R11 proíbem — a edição contra a compra, e o check-in contra o
cancelamento.

Cada teste força o intercalamento exato com duas conexões de verdade e uma barreira no meio
do caminho: a transação A para no ponto crítico, a transação B faz a sua parte inteira e
commita, e só então A continua. Não é sorte de escalonamento — é a ordem que produz a
violação, montada de propósito.

Todas as chamadas são às **funções de serviço do próprio produto**, com as transações reais;
nada aqui é mock. É o que a leitura do código sugere (`editar_evento` conta as vagas
ocupadas e só depois grava, sem travar a linha do evento; `registrar_check_in` revalida o
status na leitura mas grava sem revalidar) e é o que estes testes provam ou desmentem.
"""

from __future__ import annotations

import sys
import threading
import time
import uuid

import pytest

# O código do produto é montado de `./app` em `/srv/app` (compose.yaml).
sys.path.insert(0, "/srv/app")

from catraca import db  # noqa: E402
from catraca.dominio.erros import ErroDeValidacao  # noqa: E402
from catraca.dominio.estados import (  # noqa: E402
    MENSAGEM_CHECKIN_LIBERADO,
    MENSAGEM_EVENTO_CANCELADO,
)
from catraca.features.cancelamento import servico as cancelamento  # noqa: E402
from catraca.features.checkin import servico as checkin  # noqa: E402
from catraca.features.compra import inventario  # noqa: E402
from catraca.features.eventos import servico as eventos  # noqa: E402

from apoio import criar_e_publicar, daqui_a, inicio_padrao  # noqa: E402

SEGUNDOS_DE_ESPERA = 30.0
CARTAO_QUE_APROVA = "4000000000000001"


def _ocupadas(banco, evento_id: str) -> int:
    return banco.um(
        "select count(*) as n from ingressos"
        " where evento_id = %s and status in ('pending', 'confirmed')",
        (evento_id,),
    )["n"]


def _lotacao(banco, evento_id: str) -> int:
    return banco.um("select lotacao from eventos where id = %s", (evento_id,))["lotacao"]


def _comprar_pela_api(api, evento_id: str, quantas: int = 1) -> None:
    for indice in range(quantas):
        resposta = api.post(
            f"/api/partner/events/{evento_id}/purchases",
            json={
                "buyerEmail": f"corrida{indice}-{uuid.uuid4().hex[:6]}@example.com",
                "cardNumber": CARTAO_QUE_APROVA,
            },
        )
        assert resposta.status_code == 202, resposta.text[:300]


def _esperar_confirmado(banco, evento_id: str, limite: float = 20.0) -> None:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if banco.um(
            "select count(*) as n from ingressos"
            " where evento_id = %s and status = 'confirmed'",
            (evento_id,),
        )["n"]:
            return
        time.sleep(0.3)
    raise AssertionError("o ingresso não ficou confirmed a tempo")


@pytest.mark.rajada
def test_r03_edicao_concorrente_nao_reduz_a_lotacao_abaixo_do_ocupado(
    banco, api, organizador_a
) -> None:
    """Uma compra viva — já com a trava da linha do evento na mão — durante uma edição.

    É o pior caso de R03: a vaga que a compra vai ocupar ainda não é visível para quem
    conta, e a edição pode gravar uma lotação menor que o total que vai existir. A compra
    é legítima (o evento tinha vaga livre quando ela começou); o que R03 proíbe é o
    RESULTADO — mais ingressos vendidos do que lugares.
    """
    evento_id = criar_e_publicar(
        organizador_a,
        nome=f"R03 corrida {uuid.uuid4().hex[:6]}",
        inicio=inicio_padrao(),
        local="Bar do Zé",
        lotacao=5,
        preco="100,00",
    )
    _comprar_pela_api(api, evento_id, quantas=3)
    assert _ocupadas(banco, evento_id) == 3

    barreira = threading.Event()
    liberar = threading.Event()
    contagem_original = inventario.vagas_ocupadas

    def contagem_com_barreira(conn, identificador):
        """Conta como o produto conta — e, na compra, segura o resultado na mão.

        O ponto da pausa é DEPOIS da trava do evento (que `abrir_compra` toma antes de
        contar) e ANTES do INSERT: a compra já reservou a linha, e a vaga dela ainda não
        existe para quem lê de fora.
        """
        total = contagem_original(conn, identificador)
        if threading.current_thread().name == "compra":
            barreira.set()
            liberar.wait(SEGUNDOS_DE_ESPERA)
        return total

    resultado_da_compra: dict[str, object] = {}
    resultado_da_edicao: dict[str, object] = {}

    def comprar_com_a_trava_na_mao() -> None:
        try:
            with db.conexao() as conn:
                resultado_da_compra["compra"] = inventario.abrir_compra(
                    conn,
                    evento_id=evento_id,
                    canal="partner",
                    comprador_email="corrida@example.com",
                    final_cartao="0001",
                )
        except Exception as erro:  # noqa: BLE001 — o teste relata o que veio
            resultado_da_compra["erro"] = erro

    def editar_com_lotacao_menor() -> None:
        try:
            with db.conexao() as conn:
                eventos.editar_evento(
                    conn,
                    evento_id,
                    nome="R03 corrida",
                    inicio=daqui_a(),
                    local="Bar do Zé",
                    lotacao=3,
                    preco_centavos=10000,
                )
            resultado_da_edicao["ok"] = True
        except ErroDeValidacao as recusa:
            resultado_da_edicao["recusada"] = str(recusa)
        except Exception as erro:  # noqa: BLE001 — o teste relata o que veio
            resultado_da_edicao["erro"] = erro

    thread_da_compra = threading.Thread(target=comprar_com_a_trava_na_mao, name="compra")
    thread_da_edicao = threading.Thread(target=editar_com_lotacao_menor, name="edicao")
    inventario.vagas_ocupadas = contagem_com_barreira
    thread_da_compra.start()
    try:
        assert barreira.wait(SEGUNDOS_DE_ESPERA), "a compra não chegou à contagem"

        # A edição começa com a compra viva. Com a trava no lugar, ela ESPERA; sem a
        # trava, ela conta 3 (a compra ainda não commitou) e grava 3 depois.
        thread_da_edicao.start()
        time.sleep(1.0)
    finally:
        liberar.set()
        thread_da_compra.join(SEGUNDOS_DE_ESPERA)
        thread_da_edicao.join(SEGUNDOS_DE_ESPERA)
        inventario.vagas_ocupadas = contagem_original

    assert "erro" not in resultado_da_compra, f"a compra falhou: {resultado_da_compra['erro']!r}"
    compra = resultado_da_compra["compra"]
    assert compra.ingresso is not None, f"a compra devia ter passado: {compra.erro}"

    # A edição para 3 tinha de ser recusada: com a compra da frente commitada, são 4
    # vagas ocupadas.
    assert "recusada" in resultado_da_edicao, (
        "a edição devia ter sido recusada com a compra da frente já commitada; veio "
        f"{resultado_da_edicao!r}"
    )

    ocupadas, lotacao = _ocupadas(banco, evento_id), _lotacao(banco, evento_id)
    assert ocupadas <= lotacao, (
        f"R03 violado sob concorrência: {ocupadas} vagas ocupadas com lotação {lotacao} — "
        "a edição contou antes de a compra commitar e gravou depois"
    )


@pytest.mark.rajada
def test_r11_check_in_concorrente_nao_usa_ingresso_estornado(banco, api, organizador_a) -> None:
    """Um check-in que lê o evento antes do cancelamento e grava depois dele.

    O ingresso estornado não pode ser marcado como usado, nem o organizador pode ver
    "Entrada liberada" para um ingresso que o cancelamento já estornou.
    """
    evento_id = criar_e_publicar(
        organizador_a,
        nome=f"R11 corrida {uuid.uuid4().hex[:6]}",
        inicio=inicio_padrao(),
        local="Sala 3",
        lotacao=2,
        preco="50,00",
    )
    _comprar_pela_api(api, evento_id, quantas=1)
    _esperar_confirmado(banco, evento_id)

    ingresso = banco.um(
        "select id, codigo, status, check_in_em from ingressos where evento_id = %s",
        (evento_id,),
    )
    codigo = ingresso["codigo"]
    organizador_id = banco.um(
        "select organizador_id from eventos where id = %s", (evento_id,)
    )["organizador_id"]

    barreira = threading.Event()
    liberar = threading.Event()
    ler_ingresso_original = checkin._ingresso_do_evento

    def ler_ingresso_com_barreira(conn, identificador, codigo_lido):
        """Lê o ingresso como o produto lê — e segura a transação logo DEPOIS.

        É o ponto crítico: o evento já foi lido como `published` e o ingresso como
        `confirmed`; o que vier entre esta leitura e o UPDATE é o que decide se um
        ingresso estornado pode ser marcado como usado.
        """
        lido = ler_ingresso_original(conn, identificador, codigo_lido)
        if threading.current_thread().name == "checkin":
            barreira.set()
            liberar.wait(SEGUNDOS_DE_ESPERA)
        return lido

    resultado: dict[str, object] = {}

    def fazer_check_in() -> None:
        try:
            with db.conexao() as conn:
                resultado["mensagem"] = checkin.registrar_check_in(conn, evento_id, codigo)
        except Exception as erro:  # noqa: BLE001 — o teste relata o que veio
            resultado["erro"] = erro

    checkin._ingresso_do_evento = ler_ingresso_com_barreira
    thread = threading.Thread(target=fazer_check_in, name="checkin")
    thread.start()
    try:
        assert barreira.wait(SEGUNDOS_DE_ESPERA), "o check-in não chegou à leitura do ingresso"

        # O cancelamento inteiro, com a trava e o commit, enquanto o check-in está parado
        # com as duas leituras velhas na mão (evento `published`, ingresso `confirmed`).
        with db.conexao() as conn:
            cancelamento.cancelar_evento(conn, evento_id, organizador_id)
    finally:
        liberar.set()
        thread.join(SEGUNDOS_DE_ESPERA)
        checkin._ingresso_do_evento = ler_ingresso_original

    depois = banco.um(
        "select status, check_in_em from ingressos where id = %s", (ingresso["id"],)
    )

    assert depois["check_in_em"] is None, (
        "R11 violado sob concorrência: o check-in marcou como usado um ingresso que o "
        f"cancelamento estornou (status {depois['status']!r}, "
        f"mensagem devolvida {resultado.get('mensagem')!r})"
    )
    assert resultado.get("mensagem") != MENSAGEM_CHECKIN_LIBERADO, (
        "R11 violado sob concorrência: o organizador viu 'Entrada liberada' num evento "
        "que o cancelamento já havia estornado"
    )
    assert resultado.get("mensagem") == MENSAGEM_EVENTO_CANCELADO, (
        f"esperado {MENSAGEM_EVENTO_CANCELADO!r}, veio {resultado.get('mensagem')!r}"
    )
