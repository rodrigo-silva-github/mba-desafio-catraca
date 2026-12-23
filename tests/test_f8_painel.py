"""F8 — Painel do evento (R12): F8-C1..C5 e as arestas X15, X16, X17, X18.

Dois níveis, de propósito:

* **Camada de serviço, contra o banco de verdade** (sem marcador). Monta o cenário com
  `banco.executar` e chama `painel.servico.calcular_painel` com uma conexão real. É aqui
  que ficam as três armadilhas de R12, todas determinísticas e sem depender do gateway:
  Confirmados incluir quem fez check-in, Receita pelo preço de CADA compra (X16) e
  Estornados ficando fora de Confirmados e Receita.
* **HTTP, o caminho que o avaliador percorre.** Abre a página de gestão (R04) e lê o
  bloco do painel; cobre a aresta X15 (painel para o dono), o escopo de R13 (X18) e o
  painel depois do cancelamento.

**X17 (E17 F7→F8).** Em paralelo, F7 vive em outro worktree: não há rota de cancelamento
aqui. Por isso a maior parte de X17 roda semeando o estado FINAL direto no banco (evento
`cancelled`, confirmados `refunded`, pendentes `cancelled`) e conferindo o painel. O item
que exercita a rota de verdade (`/cancelar`) fica marcado `@pytest.mark.integra`, porque
só passa depois que F7 entrar na `main`.

Nada aqui é mock: o produto roda de verdade e o banco é o de verdade.
"""

from __future__ import annotations

import os
import sys
import time
import uuid

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row

# O código do produto é montado de `./app` em `/srv/app` (compose.yaml); o container de
# testes não traz o app no PYTHONPATH, então apontamos para o checkout para exercitar a
# camada de serviço de verdade (mesmo padrão de test_f1_eventos.py e test_f6_checkin.py).
sys.path.insert(0, "/srv/app")

from catraca.dominio.estados import (  # noqa: E402
    EVENTO_CANCELADO,
    EVENTO_PUBLICADO,
    INGRESSO_CANCELADO,
    INGRESSO_CONFIRMADO,
    INGRESSO_ESTORNADO,
    INGRESSO_PENDENTE,
    INGRESSO_RECUSADO,
)
from catraca.features.compra import inventario  # noqa: E402
from catraca.features.eventos import servico as eventos_servico  # noqa: E402
from catraca.features.painel import servico as painel_servico  # noqa: E402

from apoio import (  # noqa: E402
    CARTAO_APROVA_RAPIDO,
    ORGANIZADOR_A,
    ORGANIZADOR_B,
    PARTICIPANTE,
    criar_e_publicar,
    editar,
    entrar,
)

URL_DO_BANCO = os.environ.get("DATABASE_URL", "postgresql://catraca:***@db:5432/catraca")
ORGANIZADOR_A_ID = "usr_organizador_a"
ORGANIZADOR_B_ID = "usr_organizador_b"

# Os seis rótulos exatos de R12, na ordem em que o painel os mostra.
ROTULOS_DO_PAINEL = (
    "Confirmados",
    "Pendentes",
    "Check-ins",
    "Vagas disponíveis",
    "Receita",
    "Estornados",
)


# ------------------------------------------------------------------ utilidades


def _id(prefixo: str) -> str:
    return f"{prefixo}_{uuid.uuid4().hex[:8]}"


def _codigo() -> str:
    return uuid.uuid4().hex[:8].upper()


@pytest.fixture()
def conexao():
    """Conexão real com o banco do produto, para exercitar `servico` diretamente."""
    con = psycopg.connect(URL_DO_BANCO, row_factory=dict_row, autocommit=True)
    try:
        yield con
    finally:
        con.close()


def cliente(base_url: str) -> httpx.Client:
    return httpx.Client(base_url=base_url, follow_redirects=False, timeout=30.0)


def semear_evento(
    banco,
    *,
    organizador_id: str = ORGANIZADOR_A_ID,
    status: str = EVENTO_PUBLICADO,
    lotacao: int = 10,
    preco_centavos: int = 10000,
) -> str:
    """Insere um evento direto no banco e devolve o id (sem depender do formulário)."""
    evento_id = _id("evt")
    banco.executar(
        """
        insert into eventos (id, organizador_id, nome, inicio, local, lotacao, preco_centavos, status)
        values (%s, %s, %s, now() + interval '30 days', %s, %s, %s, %s)
        """,
        (evento_id, organizador_id, f"Evento {evento_id}", "Bar do Zé", lotacao, preco_centavos, status),
    )
    return evento_id


def emitir_ingresso(
    banco,
    evento_id: str,
    *,
    status: str,
    preco_centavos: int = 10000,
    com_check_in: bool = False,
) -> str:
    """Grava um ingresso do evento direto no banco e devolve o id.

    `com_check_in=True` grava `check_in_em = now()`: é o que prova que Confirmados conta
    o ingresso que já passou pelo check-in (check-in não é status, R10/R12).
    """
    ingresso_id = _id("tkt")
    if com_check_in:
        banco.executar(
            "insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos, check_in_em)"
            " values (%s, %s, %s, %s, 'web', %s, now())",
            (ingresso_id, _codigo(), evento_id, status, preco_centavos),
        )
    else:
        banco.executar(
            "insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos)"
            " values (%s, %s, %s, %s, 'web', %s)",
            (ingresso_id, _codigo(), evento_id, status, preco_centavos),
        )
    return ingresso_id


def calcular(conexao, banco, evento_id: str):
    """Carrega o evento e calcula o painel pela camada de serviço (o produto de verdade)."""
    evento = eventos_servico.carregar_evento(conexao, evento_id)
    assert evento is not None
    return painel_servico.calcular_painel(conexao, evento)


def _contagem_no_banco(banco, evento_id: str, status: str) -> int:
    return banco.um(
        "select count(*) as n from ingressos where evento_id = %s and status = %s",
        (evento_id, status),
    )["n"]


def _esperar_confirmados(banco, evento_id: str, alvo: int, limite: float = 25.0) -> None:
    """Espera o gateway confirmar ingressos do evento (o pagamento é assíncrono, R06/R08)."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if _contagem_no_banco(banco, evento_id, INGRESSO_CONFIRMADO) >= alvo:
            return
        time.sleep(0.25)
    raise AssertionError(f"o evento {evento_id} não chegou a {alvo} confirmados em {limite}s")


# --------------------------------------------------- F8: evento novo, seis zeros


def test_f8_evento_sem_ingressos_devolve_seis_zeros_e_vagas_igual_lotacao(conexao, banco) -> None:
    """Evento novo, sem nada: Confirmados/Pendentes/Check-ins/Receita/Estornados = 0.

    E Vagas disponíveis = lotação: o painel não inventa ocupação onde não há ingresso.
    """
    evento = semear_evento(banco, lotacao=7)

    painel = calcular(conexao, banco, evento)

    assert painel.confirmados == 0
    assert painel.pendentes == 0
    assert painel.check_ins == 0
    assert painel.receita_centavos == 0
    assert painel.estornados == 0
    assert painel.vagas_disponiveis == 7, "sem ingressos, todas as vagas estão livres"


# ------------------------------------------------ F8-C1/C3/C5: mistura montada à mão


def test_f8_c5_mistura_no_banco_bate_com_o_estado_dos_ingressos(conexao, banco) -> None:
    """A mistura de R12: 3 confirmed (um com check-in), 2 pending, declined/cancelled/refunded.

    Confirmados 3, Pendentes 2, Check-ins 1, Estornados 1, Receita = soma dos 3 confirmados,
    Vagas disponíveis = lotação − 5 (pendentes MAIS confirmados ocupam vaga, R05).
    """
    evento = semear_evento(banco, lotacao=10)
    # 3 confirmados, um deles já passou pelo check-in; preços 100 + 100 + 150.
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000, com_check_in=True)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=15000)
    # 2 pendentes, 1 recusado, 1 cancelado, 1 estornado.
    emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE)
    emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE)
    emitir_ingresso(banco, evento, status=INGRESSO_RECUSADO)
    emitir_ingresso(banco, evento, status=INGRESSO_CANCELADO)
    emitir_ingresso(banco, evento, status=INGRESSO_ESTORNADO)

    painel = calcular(conexao, banco, evento)

    assert painel.confirmados == 3
    assert painel.pendentes == 2
    assert painel.check_ins == 1
    assert painel.estornados == 1
    assert painel.receita_centavos == 35000, "100 + 100 + 150, o preço de cada compra"
    assert painel.vagas_disponiveis == 5, "10 − (2 pendentes + 3 confirmados), R05"

    # Conferência cruzada: o painel bate com o que o banco guarda, status a status.
    assert painel.confirmados == _contagem_no_banco(banco, evento, INGRESSO_CONFIRMADO)
    assert painel.pendentes == _contagem_no_banco(banco, evento, INGRESSO_PENDENTE)
    assert painel.estornados == _contagem_no_banco(banco, evento, INGRESSO_ESTORNADO)


def test_f8_c1_confirmados_inclui_quem_ja_fez_check_in(conexao, banco) -> None:
    """A armadilha 1: Confirmados NÃO exclui quem já passou pelo check-in (R12, F8-C1).

    Dois confirmados, um já usado. Confirmados = 2 (o usado continua contando) e
    Check-ins = 1. Check-in é campo (`check_in_em`), não status: nada muda de `confirmed`.
    """
    evento = semear_evento(banco)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, com_check_in=True)

    painel = calcular(conexao, banco, evento)

    assert painel.confirmados == 2, "o confirmado que fez check-in continua confirmado"
    assert painel.check_ins == 1
    assert painel.confirmados >= painel.check_ins


def test_f8_c1_check_ins_conta_so_confirmado_com_check_in(conexao, banco) -> None:
    """Check-ins só conta `confirmed` COM `check_in_em` — nem pendente, nem sem check-in.

    Um `pending` com `check_in_em` (estado que só existe no banco, para isolar a conta)
    NÃO entra em Check-ins: R12 diz "ingressos confirmados que já passaram pelo check-in".
    """
    evento = semear_evento(banco)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)  # sem check-in
    emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE, com_check_in=True)  # não conta

    painel = calcular(conexao, banco, evento)

    assert painel.check_ins == 0
    assert painel.confirmados == 1
    assert painel.pendentes == 1


# --------------------------------------------- F8-C2 / X16: o preço de cada compra


def test_f8_c2_x16_receita_soma_o_preco_de_cada_compra(conexao, banco) -> None:
    """A armadilha 2 / X16: Receita usa o preço GRAVADO em cada ingresso (R03).

    Três compras confirmadas de R$ 100, R$ 100 e R$ 150 — o preço do evento mudou no meio
    (100 → 150) — dão Confirmados 3 e Receita R$ 350,00, NÃO o preço atual × 3
    (150 × 3 = 450,00). Mudar o preço do evento não reescreve o passado.
    """
    evento = semear_evento(banco, lotacao=10, preco_centavos=10000)  # preço atual: R$ 100
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)

    # O organizador altera o preço do evento entre compras (R03): 100 → 150.
    banco.executar("update eventos set preco_centavos = 15000 where id = %s", (evento,))
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=15000)

    painel = calcular(conexao, banco, evento)

    assert painel.confirmados == 3
    assert painel.receita_centavos == 35000, "R$ 350,00 = 100 + 100 + 150 gravados na compra"

    # A prova da armadilha: o preço ATUAL do evento × 3 daria outro número.
    preco_atual = eventos_servico.carregar_evento(conexao, evento).preco_centavos
    assert preco_atual == 15000
    assert painel.receita_centavos != preco_atual * painel.confirmados


def test_f8_c2_receita_de_dois_confirmados_com_precos_diferentes(conexao, banco) -> None:
    """Duas compras, dois preços: a receita é a soma dos preços, não o preço atual × 2."""
    evento = semear_evento(banco, lotacao=5, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)

    banco.executar("update eventos set preco_centavos = 15000 where id = %s", (evento,))
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=15000)

    painel = calcular(conexao, banco, evento)

    assert painel.confirmados == 2
    assert painel.receita_centavos == 25000, "100 + 150, nunca 150 × 2"
    assert painel.receita_centavos == 25000 != 15000 * 2


# ----------------------------------------- F8-C3: estornado não é confirmado nem receita


def test_f8_c3_estornado_fica_fora_de_confirmados_e_receita(conexao, banco) -> None:
    """A armadilha 3: `refunded` aparece só em Estornados (nem Confirmados, nem Receita)."""
    evento = semear_evento(banco, lotacao=5)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_ESTORNADO, preco_centavos=10000)

    painel = calcular(conexao, banco, evento)

    assert painel.confirmados == 1, "o estornado não conta como confirmado"
    assert painel.estornados == 1
    assert painel.receita_centavos == 10000, "o estorno não é receita"
    assert painel.vagas_disponiveis == 4, "só o confirmado ocupa vaga; o estornado não"


# ------------------------------------- F8-C4 / X17: vagas de R05, zero em cancelado


def test_f8_c4_vagas_disponiveis_e_o_mesmo_numero_de_r05(conexao, banco) -> None:
    """Vagas disponíveis do painel IGUALA `compra.inventario.vagas_disponiveis` (R05)."""
    evento = semear_evento(banco, lotacao=10)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)
    emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE)

    painel = calcular(conexao, banco, evento)
    do_inventario = inventario.vagas_disponiveis(conexao, eventos_servico.carregar_evento(conexao, evento))

    assert painel.vagas_disponiveis == do_inventario == 7


def test_f8_c4_vagas_zero_em_evento_cancelado(conexao, banco) -> None:
    """Em evento cancelado, Vagas disponíveis é ZERO (R05), sem afetar os outros números."""
    evento = semear_evento(banco, lotacao=10)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)
    assert calcular(conexao, banco, evento).vagas_disponiveis == 9

    banco.executar("update eventos set status = %s, cancelado_em = now() where id = %s", (EVENTO_CANCELADO, evento))

    painel = calcular(conexao, banco, evento)
    assert painel.vagas_disponiveis == 0, "evento cancelado não vende mais vaga (R05, R11)"


def test_f8_x17_apos_cancelamento_semeado_confirmados_viram_estornados(conexao, banco) -> None:
    """X17 (maior parte, sem depender de F7): semeia o estado FINAL e confere o painel.

    Antes: 3 confirmados (R$ 100, R$ 100, R$ 150) e 1 pendente.
    Depois do cancelamento (estado final de F7: evento `cancelled`, confirmados
    `refunded`, pendentes `cancelled`): Estornados 3, Confirmados 0, Receita 0,
    Pendentes 0, Vagas 0.
    """
    evento = semear_evento(banco, lotacao=10)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=15000)
    emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE)

    antes = calcular(conexao, banco, evento)
    assert antes.confirmados == 3
    assert antes.receita_centavos == 35000
    assert antes.vagas_disponiveis == 6

    # Estado final de F7, semeado direto (a rota de cancelamento vive em outro worktree).
    banco.executar("update eventos set status = %s, cancelado_em = now() where id = %s", (EVENTO_CANCELADO, evento))
    banco.executar(
        "update ingressos set status = %s where evento_id = %s and status = %s",
        (INGRESSO_ESTORNADO, evento, INGRESSO_CONFIRMADO),
    )
    banco.executar(
        "update ingressos set status = %s where evento_id = %s and status = %s",
        (INGRESSO_CANCELADO, evento, INGRESSO_PENDENTE),
    )

    depois = calcular(conexao, banco, evento)
    assert depois.confirmados == 0
    assert depois.receita_centavos == 0, "estornado não é receita"
    assert depois.pendentes == 0
    assert depois.estornados == 3, "os confirmados de antes viram estornados (R11)"
    assert depois.vagas_disponiveis == 0, "evento cancelado: nenhuma vaga (R05)"


# ------------------------------- F8-C2 / X16 pelo fluxo real: três compras na vitrine


def test_x16_receita_de_tres_compras_reais_na_vitrine(base_url, banco) -> None:
    """X16 ponta a ponta: R$ 100 + R$ 100 + R$ 150 comprados de verdade → R$ 350,00.

    Sobe as três compras pela vitrine (F4/F3, já na `main`) com o preço do evento mudando
    no meio, espera o gateway confirmar e lê o painel. Prova que a receita usa o preço
    gravado em cada compra, não o preço atual do evento (R03, R12).
    """
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        nome = f"X16 real {uuid.uuid4().hex[:6]}"
        evento = criar_e_publicar(organizador, nome=nome, lotacao=10, preco="100,00")

        entrar(participante, *PARTICIPANTE)
        # 1ª e 2ª compras a R$ 100.
        for alvo in (1, 2):
            compra = participante.post(f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO})
            assert compra.status_code == 303, compra.text[:200]
            _esperar_confirmados(banco, evento, alvo)

        # O organizador muda o preço entre as compras: R$ 100 → R$ 150.
        # `nome=nome` mantém o nome único do evento: sem ele, o atalho `editar` renomeia
        # para o padrão dele e sujaria os testes alheios que procuram por outros nomes.
        assert editar(organizador, evento, nome=nome, preco="150,00").status_code == 303

        # 3ª compra a R$ 150.
        compra = participante.post(f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO})
        assert compra.status_code == 303, compra.text[:200]
        _esperar_confirmados(banco, evento, 3)

        # O preço atual do evento já é R$ 150; a receita somada é 100 + 100 + 150.
        pagina = organizador.get(f"/organizador/eventos/{evento}")
        assert pagina.status_code == 200
        assert 'data-painel="confirmados">3' in pagina.text
        assert "R$ 350,00" in pagina.text, "nunca 150 × 3 = R$ 450,00"


# --------------------------------------------------- X15 (E15 F1→F8): painel do dono


def test_x15_painel_aparece_para_o_dono_e_404_para_o_alheio(base_url, banco) -> None:
    """X15: o painel (os seis rótulos) aparece na página de gestão do DONO (R04).

    O organizador alheio recebe 404 e não vê nenhum número do painel (R13, X18 pela URL).
    """
    evento = semear_evento(banco, organizador_id=ORGANIZADOR_A_ID)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)

    with cliente(base_url) as dono:
        entrar(dono, *ORGANIZADOR_A)
        pagina = dono.get(f"/organizador/eventos/{evento}")
    assert pagina.status_code == 200
    for rotulo in ROTULOS_DO_PAINEL:
        assert rotulo in pagina.text, f"faltou o rótulo {rotulo!r} no painel do dono"
    assert "R$ 100,00" in pagina.text, "a receita é formatada com o filtro moeda"

    with cliente(base_url) as alheio:
        entrar(alheio, *ORGANIZADOR_B)
        resposta = alheio.get(f"/organizador/eventos/{evento}")
    assert resposta.status_code == 404, "o evento alheio não é revelado (R13)"
    assert not any(rotulo in resposta.text for rotulo in ROTULOS_DO_PAINEL)


# --------------------------------- X18 (E18 F2→F8): participante e visitante barrados


def test_x18_participante_recebe_403_e_visitante_vai_ao_login(base_url, banco) -> None:
    """X18/R13: a gestão é só do organizador. Participante 403; visitante 303 ao login.

    Nenhum número do painel vaza no corpo da resposta.
    """
    evento = semear_evento(banco, organizador_id=ORGANIZADOR_A_ID)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    with cliente(base_url) as participante:
        entrar(participante, *PARTICIPANTE)
        resposta = participante.get(f"/organizador/eventos/{evento}")
    assert resposta.status_code == 403
    assert not any(rotulo in resposta.text for rotulo in ROTULOS_DO_PAINEL)

    with cliente(base_url) as visitante:
        resposta = visitante.get(f"/organizador/eventos/{evento}")
    assert resposta.status_code == 303
    assert resposta.headers["location"].startswith("/entrar")


# ------------------------------------ X17 pleno pela rota de cancelamento (F7, integra)


@pytest.mark.integra
def test_x17_integra_cancelamento_pela_rota_zera_confirmados_e_receita(base_url, banco) -> None:
    """X17 pleno: cancela pela rota de F7 e confere o painel do evento cancelado.

    Marcado `integra` porque a rota `/cancelar` de F7 vive em outro worktree nesta onda;
    só passa depois que F7 entrar na `main`. Antes do cancelamento há 2 confirmados; depois,
    Estornados 2, Confirmados 0, Receita R$ 0,00 e Vagas 0.
    """
    evento = semear_evento(banco, organizador_id=ORGANIZADOR_A_ID, lotacao=10)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)
    emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, preco_centavos=10000)

    with cliente(base_url) as dono:
        entrar(dono, *ORGANIZADOR_A)
        cancelamento = dono.post(f"/organizador/eventos/{evento}/cancelar")
        assert cancelamento.status_code == 303, cancelamento.text[:200]

        pagina = dono.get(f"/organizador/eventos/{evento}")
    assert pagina.status_code == 200
    for rotulo in ROTULOS_DO_PAINEL:
        assert rotulo in pagina.text
    assert "R$ 0,00" in pagina.text, "sem confirmados, a receita cai a zero"
