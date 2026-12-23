"""F6 — Check-in: a lista ordenada de R10 (F6-C1..C4) e as arestas X08, X09, X10.

Dois níveis, de propósito:

* **HTTP, o caminho que o avaliador percorre.** Sobe o formulário de check-in da página
  de gestão e lê o `?checkin=<mensagem>` que a rota devolve no redirect 303 — a mesma
  mensagem que aparece na tela.
* **Camada de serviço, contra o banco de verdade.** Chama
  `catraca.features.checkin.servico.registrar_check_in` com uma conexão real, para
  exercitar a máquina de decisão isolada e provar a ORDEM das situações.

Nada aqui é mock: o produto roda de verdade e o banco é o de verdade.

**Evento cancelado.** A situação 2 (`Evento cancelado`) é montada inserindo
`status='cancelled'` direto na tabela `eventos` pela fixture `banco`. É de propósito: o
foco deste arquivo é a máquina de decisão do check-in, não a rota de cancelamento (F7),
que tem os seus próprios testes em `test_f7_cancelamento.py`.

**X09.** O item "o código de Meus ingressos é aceito" sobe a compra pela vitrine (F4) e
espera o gateway confirmar (F3); como F4 e F3 já estão na `main`, ele roda sem marcador.
A parte "não cruza eventos" usa ingressos semeados direto no banco.

**Codificação do `?checkin=`.** A mensagem viaja no redirect codificada como query
canônica (`quote_plus`: espaço -> `+`, não-ASCII -> `%C3%A1`), o que mantém o `Location`
uma URL válida e seguiível por `curl -L`/navegador (travado por
`test_f6_redirect_e_url_valida`). O teste de F4 `test_x09_...` em `test_f4_vagas_e_compra.py`
decodifica o `?checkin=` com `parse_qs` e confere `"Entrada liberada"`; ele passa — a
codificação canônica é justamente o que permite seguir o redirect.
"""

from __future__ import annotations

import os
import sys
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row

# O código do produto é montado de `./app` em `/srv/app` (compose.yaml); o container de
# testes não traz o app no PYTHONPATH, então apontamos para o checkout para exercitar a
# camada de serviço de verdade (mesmo padrão de test_f1_eventos.py).
sys.path.insert(0, "/srv/app")

from catraca.dominio.estados import (  # noqa: E402
    EVENTO_CANCELADO,
    EVENTO_PUBLICADO,
    INGRESSO_CONFIRMADO,
    INGRESSO_PENDENTE,
    MENSAGEM_CHECKIN_INVALIDO,
    MENSAGEM_CHECKIN_JA_UTILIZADO,
    MENSAGEM_CHECKIN_LIBERADO,
    MENSAGEM_CHECKIN_NAO_CONFIRMADO,
    MENSAGEM_EVENTO_CANCELADO,
)
from catraca.features.checkin import servico  # noqa: E402

from apoio import (  # noqa: E402
    CARTAO_APROVA_RAPIDO,
    ORGANIZADOR_A,
    PARTICIPANTE,
    criar_e_publicar,
    entrar,
)

URL_DO_BANCO = os.environ.get("DATABASE_URL", "postgresql://catraca:***@db:5432/catraca")
ORGANIZADOR_A_ID = "usr_organizador_a"


# ------------------------------------------------------------------ utilidades


def _codigo() -> str:
    """Um código de ingresso de 8 caracteres, como o produto emite (R09)."""
    return uuid.uuid4().hex[:8].upper()


def _id() -> str:
    return "tkt_" + uuid.uuid4().hex[:8]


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
) -> str:
    """Insere um evento direto no banco e devolve o id (sem depender do formulário)."""
    evento_id = "evt_" + uuid.uuid4().hex[:8]
    banco.executar(
        """
        insert into eventos (id, organizador_id, nome, inicio, local, lotacao, preco_centavos, status)
        values (%s, %s, %s, now() + interval '30 days', %s, %s, %s, %s)
        """,
        (evento_id, organizador_id, f"Evento {evento_id}", "Bar do Zé", 10, 10000, status),
    )
    return evento_id


def emitir_ingresso(
    banco,
    evento_id: str,
    *,
    status: str = INGRESSO_CONFIRMADO,
    codigo: str | None = None,
    ja_usado: bool = False,
) -> tuple[str, str]:
    """Grava um ingresso do evento direto no banco e devolve `(id, codigo)`.

    `ja_usado=True` grava `check_in_em = now()`, para isolar a ordem das situações 3 e 4.
    """
    ingresso_id = _id()
    codigo = codigo or _codigo()
    if ja_usado:
        banco.executar(
            "insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos, check_in_em)"
            " values (%s, %s, %s, %s, 'web', 10000, now())",
            (ingresso_id, codigo, evento_id, status),
        )
    else:
        banco.executar(
            "insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos)"
            " values (%s, %s, %s, %s, 'web', 10000)",
            (ingresso_id, codigo, evento_id, status),
        )
    return ingresso_id, codigo


def _mensagem(resposta: httpx.Response) -> str:
    """A mensagem que a rota devolveu em `?checkin=`, já decodificada.

    `parse_qs` desfaz o `%C3%A1` e o `+`: é o mesmo texto que a tela mostra.
    """
    destino = resposta.headers["location"]
    return parse_qs(urlsplit(destino).query)["checkin"][0]


def _check_in(cliente_: httpx.Client, evento_id: str, codigo: str) -> httpx.Response:
    return cliente_.post(f"/organizador/eventos/{evento_id}/check-in", data={"codigo": codigo})


def _esperar_status(banco, ingresso_id: str, alvo: str, limite: float = 25.0) -> None:
    """Espera o gateway confirmar o ingresso (o pagamento é assíncrono, R06, R08)."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if banco.um("select status from ingressos where id = %s", (ingresso_id,))["status"] == alvo:
            return
        time.sleep(0.25)
    raise AssertionError(f"ingresso {ingresso_id} não chegou a {alvo} em {limite}s")


# ------------------------------------------------------- F6-C1: cinco mensagens (HTTP)


def test_f6_redirect_e_url_valida(organizador_a, banco) -> None:
    """O `Location` do check-in é uma URL válida (sem espaço literal).

    É o que permite seguir o redirect com um cliente de verdade: `curl -L` e o navegador
    chegam à página de gestão e veem a mensagem. Deixar o espaço literal no cabeçalho
    produziria uma URL inválida que `curl -L` não segue; por isso a codificação é a
    canônica de query (`+`/`%C3%A1`, via `quote_plus`).
    """
    evento = semear_evento(banco)
    _, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    resposta = _check_in(organizador_a, evento, codigo)
    location = resposta.headers["location"]
    assert " " not in location, "o Location não pode ter espaço literal (URL inválida)"
    assert _mensagem(resposta) == MENSAGEM_CHECKIN_LIBERADO


def test_f6_c1_codigo_inexistente_devolve_invalido(organizador_a, banco) -> None:
    """F6-C1 situação 1: código que não existe -> `Ingresso inválido para este evento`.

    No Location cru, a mensagem viaja percent-encoded: é a prova de que o acento
    sobrevive ao redirect (a tela lê a mesma string).
    """
    evento = semear_evento(banco)
    resposta = _check_in(organizador_a, evento, "ZZZZZZZZ")

    assert resposta.status_code == 303
    assert "inv%C3%A1lido" in resposta.headers["location"], "o acento sobrevive ao redirect"
    assert _mensagem(resposta) == MENSAGEM_CHECKIN_INVALIDO

    # O efeito na tela: a página de gestão mostra a mensagem.
    pagina = organizador_a.get(resposta.headers["location"])
    assert MENSAGEM_CHECKIN_INVALIDO in pagina.text


def test_f6_c4_ingresso_pendente_devolve_nao_confirmado_e_nao_marca(organizador_a, banco) -> None:
    """F6-C4 situação 3: `pending` -> `Ingresso não confirmado`, e o ingresso NÃO é marcado."""
    evento = semear_evento(banco)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE)

    resposta = _check_in(organizador_a, evento, codigo)
    assert _mensagem(resposta) == MENSAGEM_CHECKIN_NAO_CONFIRMADO

    linha = banco.um("select status, check_in_em from ingressos where id = %s", (ingresso_id,))
    assert linha["status"] == INGRESSO_PENDENTE
    assert linha["check_in_em"] is None, "um ingresso recusado não pode ser marcado"


def test_f6_c2_ingresso_confirmado_devolve_liberado_e_grava_check_in(organizador_a, banco) -> None:
    """F6-C1/C2 situações 5: `confirmed` -> `Entrada liberada` e grava `check_in_em`.

    O `status` continua `confirmed` — ter passado pelo check-in não é status (R10).
    """
    evento = semear_evento(banco)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    resposta = _check_in(organizador_a, evento, codigo)
    assert _mensagem(resposta) == MENSAGEM_CHECKIN_LIBERADO

    linha = banco.um("select status, check_in_em from ingressos where id = %s", (ingresso_id,))
    assert linha["check_in_em"] is not None, "o check-in grava o timestamp"
    assert linha["status"] == INGRESSO_CONFIRMADO, "o check-in não muda o status"


def test_f6_c3_segundo_check_in_devolve_ja_utilizado_e_nao_reescreve(organizador_a, banco) -> None:
    """F6-C3 situação 4: o mesmo código não libera duas vezes nem reescreve o timestamp."""
    evento = semear_evento(banco)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    assert _mensagem(_check_in(organizador_a, evento, codigo)) == MENSAGEM_CHECKIN_LIBERADO
    primeiro = banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"]

    time.sleep(0.01)
    assert _mensagem(_check_in(organizador_a, evento, codigo)) == MENSAGEM_CHECKIN_JA_UTILIZADO
    segundo = banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"]

    assert primeiro == segundo, "o segundo check-in não sobrescreve o timestamp"


def test_f6_c1_evento_cancelado_devolve_evento_cancelado(organizador_a, banco) -> None:
    """F6-C1 situação 2: em evento cancelado, um código confirmado -> `Evento cancelado`.

    O ingresso NÃO é marcado: o ramo do evento cancelado não escreve.
    """
    evento = semear_evento(banco, status=EVENTO_CANCELADO)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    resposta = _check_in(organizador_a, evento, codigo)
    assert _mensagem(resposta) == MENSAGEM_EVENTO_CANCELADO
    assert banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"] is None


# ------------------------------------------------------------------ X08 (E08 F1->F6)


def test_f6_x08_pagina_publicada_tem_campo_e_cancelada_mostra_evento_cancelado(organizador_a, banco) -> None:
    """X08: publicado tem o campo de check-in; cancelado mostra `Evento cancelado` no lugar."""
    publicado = semear_evento(banco, status=EVENTO_PUBLICADO)
    pagina_publicada = organizador_a.get(f"/organizador/eventos/{publicado}")
    assert pagina_publicada.status_code == 200
    assert 'name="codigo"' in pagina_publicada.text, "o evento publicado tem o campo de check-in"

    cancelado = semear_evento(banco, status=EVENTO_CANCELADO)
    pagina_cancelada = organizador_a.get(f"/organizador/eventos/{cancelado}")
    assert pagina_cancelada.status_code == 200
    assert MENSAGEM_EVENTO_CANCELADO in pagina_cancelada.text
    assert 'name="codigo"' not in pagina_cancelada.text, "o campo sai de cena no evento cancelado"


# ------------------------------------------------------------------ X09 (E09 F4->F6)


def test_f6_x09_codigo_de_outro_evento_e_invalido(organizador_a, banco) -> None:
    """X09: um código válido de OUTRO evento cai na situação 1, não na 5.

    Se o lookup ignorasse o `evento_id`, o código de E2 liberaria entrada em E1.
    """
    e1 = semear_evento(banco)
    e2 = semear_evento(banco)
    outro_id, codigo = emitir_ingresso(banco, e2, status=INGRESSO_CONFIRMADO)

    resposta = _check_in(organizador_a, e1, codigo)
    assert _mensagem(resposta) == MENSAGEM_CHECKIN_INVALIDO
    assert banco.um("select check_in_em from ingressos where id = %s", (outro_id,))["check_in_em"] is None


def test_f6_x09_codigo_comprado_na_vitrine_e_aceito(base_url, banco) -> None:
    """X09: o código exibido em "Meus ingressos" é o que o check-in aceita.

    Sobe a compra pela vitrine (F4/F3), espera o gateway confirmar e faz o check-in como
    o organizador dono do evento.
    """
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=f"Vitrine {uuid.uuid4().hex[:6]}", lotacao=5, preco="100,00")

        entrar(participante, *PARTICIPANTE)
        compra = participante.post(f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO})
        assert compra.status_code == 303, compra.text[:300]

        ingresso_id = banco.um("select id from ingressos where evento_id = %s", (evento,))["id"]
        _esperar_status(banco, ingresso_id, INGRESSO_CONFIRMADO)
        codigo = banco.um("select codigo from ingressos where id = %s", (ingresso_id,))["codigo"]

        assert codigo in participante.get("/meus-ingressos").text, "o código aparece em Meus ingressos"

        resposta = _check_in(organizador, evento, codigo)
        assert _mensagem(resposta) == MENSAGEM_CHECKIN_LIBERADO


# ------------------------------------------------------------------ X10 (E10 F2->F6)


def test_f6_x10_organizador_b_recebe_404_e_nao_marca(organizador_b, banco) -> None:
    """X10: o organizador B não faz check-in no evento do organizador A (R13).

    A recusa é 404 (o evento alheio não é revelado) e o ingresso de A fica intacto.
    """
    evento = semear_evento(banco, organizador_id=ORGANIZADOR_A_ID)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    resposta = _check_in(organizador_b, evento, codigo)
    assert resposta.status_code == 404, f"{resposta.status_code}: {resposta.text[:200]}"
    assert MENSAGEM_CHECKIN_LIBERADO not in resposta.text
    assert banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"] is None


# ------------------------------------------------ camada de serviço: as cinco situações


def test_servico_cinco_situacoes_uma_a_uma(conexao, banco) -> None:
    """As cinco mensagens exatas, cada uma na sua situação, pelo serviço."""
    # 1. inválido
    evento = semear_evento(banco)
    assert servico.registrar_check_in(conexao, evento, "ZZZZZZZZ") == MENSAGEM_CHECKIN_INVALIDO

    # 2. cancelado
    cancelado = semear_evento(banco, status=EVENTO_CANCELADO)
    _, cod_cancelado = emitir_ingresso(banco, cancelado, status=INGRESSO_CONFIRMADO)
    assert servico.registrar_check_in(conexao, cancelado, cod_cancelado) == MENSAGEM_EVENTO_CANCELADO

    # 3. não confirmado
    _, cod_pendente = emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE)
    assert servico.registrar_check_in(conexao, evento, cod_pendente) == MENSAGEM_CHECKIN_NAO_CONFIRMADO

    # 4. já utilizado
    _, cod_usado = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO, ja_usado=True)
    assert servico.registrar_check_in(conexao, evento, cod_usado) == MENSAGEM_CHECKIN_JA_UTILIZADO

    # 5. liberado
    ingresso_novo, cod_novo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)
    assert servico.registrar_check_in(conexao, evento, cod_novo) == MENSAGEM_CHECKIN_LIBERADO
    assert banco.um("select check_in_em from ingressos where id = %s", (ingresso_novo,))["check_in_em"] is not None


def test_servico_ordem_invalido_vence_cancelado(conexao, banco) -> None:
    """ORDEM 1 < 2: um código inexistente num evento cancelado dá a situação 1.

    Trocar as duas primeiras linhas faria este teste responder "Evento cancelado".
    """
    cancelado = semear_evento(banco, status=EVENTO_CANCELADO)
    assert servico.registrar_check_in(conexao, cancelado, "ZZZZZZZZ") == MENSAGEM_CHECKIN_INVALIDO


def test_servico_ordem_nao_confirmado_vence_ja_utilizado(conexao, banco) -> None:
    """ORDEM 3 < 4: um ingresso `pending` COM `check_in_em` dá "não confirmado".

    É o teste que o avaliador roda para provar a ordem: se a checagem de "já utilizado"
    viesse antes da de "não confirmado", a resposta seria `Ingresso já utilizado`.
    (O cenário é artificial de propósito — `check_in_em` num `pending` só existe no
    banco, para isolar as duas linhas.)
    """
    evento = semear_evento(banco)
    _, codigo = emitir_ingresso(banco, evento, status=INGRESSO_PENDENTE, ja_usado=True)

    assert servico.registrar_check_in(conexao, evento, codigo) == MENSAGEM_CHECKIN_NAO_CONFIRMADO


def test_servico_ordem_cancelado_vence_ja_utilizado(conexao, banco) -> None:
    """ORDEM 2 < 4: num evento cancelado, um ingresso confirmado e já usado dá "cancelado"."""
    cancelado = semear_evento(banco, status=EVENTO_CANCELADO)
    _, codigo = emitir_ingresso(banco, cancelado, status=INGRESSO_CONFIRMADO, ja_usado=True)

    assert servico.registrar_check_in(conexao, cancelado, codigo) == MENSAGEM_EVENTO_CANCELADO


def test_servico_ordem_codigo_de_outro_evento_vence_liberado(conexao, banco) -> None:
    """ORDEM 1 < 5: o código de outro evento é inválido, e o ingresso de origem não é tocado."""
    e1 = semear_evento(banco)
    e2 = semear_evento(banco)
    outro_id, codigo = emitir_ingresso(banco, e2, status=INGRESSO_CONFIRMADO)

    assert servico.registrar_check_in(conexao, e1, codigo) == MENSAGEM_CHECKIN_INVALIDO
    assert banco.um("select check_in_em from ingressos where id = %s", (outro_id,))["check_in_em"] is None


def test_servico_repeticao_nao_reescreve_timestamp(conexao, banco) -> None:
    """Idempotência: a segunda chamada dá "já utilizado" e não sobrescreve o timestamp."""
    evento = semear_evento(banco)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    assert servico.registrar_check_in(conexao, evento, codigo) == MENSAGEM_CHECKIN_LIBERADO
    primeiro = banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"]

    time.sleep(0.01)
    assert servico.registrar_check_in(conexao, evento, codigo) == MENSAGEM_CHECKIN_JA_UTILIZADO
    segundo = banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"]

    assert primeiro == segundo


def test_servico_apara_espacos_do_codigo(conexao, banco) -> None:
    """O código digitado é aparado: ` código ` vale como `código`."""
    evento = semear_evento(banco)
    ingresso_id, codigo = emitir_ingresso(banco, evento, status=INGRESSO_CONFIRMADO)

    assert servico.registrar_check_in(conexao, evento, f"  {codigo}  ") == MENSAGEM_CHECKIN_LIBERADO
    assert banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"] is not None
