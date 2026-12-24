"""F3 — Pagamentos: o gateway simulado e a resposta assíncrona no produto.

Contrato coberto aqui (PRD §7.1, F3-C1..F3-C8) e os cross-feature que dependem de
F4 (onda 2), marcados `integra`.

Como o teste roda: tudo contra o ambiente de verdade, pela rede do compose — o
gateway por HTTP (`GATEWAY_URL`), o produto pela rota interna de callback e o banco
pela fixture `banco`. Nada de mock.

Atrasos: o modo do gateway depende de QUEM sobe o ambiente. `./scripts/gates.sh` sobe
um ambiente isolado em `GATEWAY_SPEED=rapido` (ADR 0005), que divide o atraso por 10 SEM
mudar o veredito. Já `./scripts/up.sh` — o caminho do avaliador, que sobe o produto
normalmente — roda no modo PADRÃO (`normal`), com a tabela do brief (2–5 s para o `0001`,
30–40 s para `0003`/`0004`). Por isso a suíte NÃO assume um modo fixo: lê o modo vigente
em `GET /saude` e compara o `atraso_ms` da resposta `202` com a faixa correspondente
(ver `FAIXAS_POR_MODO`), em vez de dormir 40 s.
"""

from __future__ import annotations

import importlib
import sys
import time
import types
import uuid
from datetime import datetime, timezone

import httpx
import pytest

from apoio import (
    CARTAO_APROVA_LENTO,
    CARTAO_APROVA_RAPIDO,
    CARTAO_RECUSA_LENTO,
    comprar_pela_api,
    esperar,
)

# --------------------------------------------------------------------------
# Importar o módulo REAL do produto (`pagamentos.cliente`) sem puxar a árvore de
# features: a imagem de testes não traz as dependências de web (fastapi etc.), então
# `catraca.features` não importa. O módulo só precisa de `catraca.config` e
# `catraca.dominio.*`, que importam — então criamos os dois pacotes-pai como
# casquinha (só com `__path__`) e carregamos o arquivo de verdade.
# --------------------------------------------------------------------------

_RAIZ_DO_APP = "/srv/app"


def _carregar_cliente():
    if _RAIZ_DO_APP not in sys.path:
        sys.path.insert(0, _RAIZ_DO_APP)
    import catraca  # noqa: F401

    for pacote in ("catraca.features", "catraca.features.pagamentos"):
        if pacote not in sys.modules:
            casquinha = types.ModuleType(pacote)
            casquinha.__path__ = [f"{_RAIZ_DO_APP}/{pacote.replace('.', '/')}"]
            sys.modules[pacote] = casquinha
    return importlib.import_module("catraca.features.pagamentos.cliente")


cliente = _carregar_cliente()

# Os quatro finais da tabela do brief (o produto manda só os 4 últimos dígitos).
FINAL_APROVA_RAPIDO = "0001"
FINAL_RECUSA_RAPIDO = "0002"
FINAL_APROVA_LENTO = "0003"
FINAL_RECUSA_LENTO = "0004"

CAMINHO_DO_CALLBACK = "/internos/pagamentos/callback"

# `atraso_ms` esperado conforme o modo do gateway (normal = tabela do brief; rápido
# = atraso/10, com piso de 0,2 s). Ver ADR 0005.
FAIXAS_POR_MODO = {
    "normal": {"rapido": (2000, 5000), "lento": (30000, 40000)},
    "rapido": {"rapido": (200, 500), "lento": (3000, 4000)},
}


# ------------------------------------------------------------------ utilidades


def _nova_referencia() -> str:
    return "cob_" + uuid.uuid4().hex[:12]


def _solicitar(url_do_gateway: str, final: str, *, referencia: str | None = None) -> tuple[str, httpx.Response]:
    ref = referencia or _nova_referencia()
    resposta = httpx.post(
        f"{url_do_gateway}/cobrancas",
        json={
            "referencia": ref,
            "valor_centavos": 10000,
            "final_cartao": final,
            "callback_url": f"http://app:8000{CAMINHO_DO_CALLBACK}",
        },
        timeout=10.0,
    )
    return ref, resposta


def _cobranca(url_do_gateway: str, referencia: str) -> dict | None:
    lista = httpx.get(f"{url_do_gateway}/cobrancas", timeout=10.0).json()
    for item in lista:
        if item["referencia"] == referencia:
            return item
    return None


def _modo_do_gateway(url_do_gateway: str) -> str:
    return httpx.get(f"{url_do_gateway}/saude", timeout=10.0).json()["modo"]


def _esperar_cobranca(url_do_gateway: str, referencia: str, limite: float = 6.0) -> dict:
    """Espera a cobrança aparecer no gateway (a solicitação sai numa thread)."""
    fim = time.monotonic() + limite
    while True:
        encontrada = _cobranca(url_do_gateway, referencia)
        if encontrada is not None:
            return encontrada
        if time.monotonic() >= fim:
            raise AssertionError(f"o gateway não recebeu a cobrança {referencia}")
        time.sleep(0.25)


def _callback(base_url: str, referencia: str, resultado: str) -> httpx.Response:
    return httpx.post(
        f"{base_url}{CAMINHO_DO_CALLBACK}",
        json={"referencia": referencia, "resultado": resultado},
        timeout=10.0,
    )


def _organizador_id(banco) -> str:
    return banco.um(
        "select id from usuarios where email = %s", ("ana.organizadora@catraca.dev",)
    )["id"]


def _criar_ingresso(banco, *, status: str = "pending", final: str = "0001") -> tuple[str, str, str]:
    """Insere evento + ingresso direto no banco e devolve (evento, ingresso, referência)."""
    evento_id = "evt_" + uuid.uuid4().hex[:8]
    ingresso_id = "tkt_" + uuid.uuid4().hex[:8]
    referencia = _nova_referencia()
    banco.executar(
        """
        insert into eventos (id, organizador_id, nome, inicio, local, lotacao,
                             preco_centavos, status)
        values (%s, %s, 'Evento F3', now() + interval '30 days', 'Bar', 10, 10000, 'published')
        """,
        (evento_id, _organizador_id(banco)),
    )
    banco.executar(
        """
        insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos,
                               final_cartao, referencia_pagamento)
        values (%s, %s, %s, %s, 'partner', 10000, %s, %s)
        """,
        (ingresso_id, uuid.uuid4().hex[:8].upper(), evento_id, status, final, referencia),
    )
    return evento_id, ingresso_id, referencia


# --------------------------------------------------------- F3-C1 / F3-C2 gateway


def test_gateway_decide_pelo_final_do_cartao(url_do_gateway: str) -> None:
    """F3-C1: 0001 aprova, 0002 recusa, 0003 aprova, 0004 recusa, outro recusa."""
    esperado = {
        FINAL_APROVA_RAPIDO: "approved",
        FINAL_RECUSA_RAPIDO: "declined",
        FINAL_APROVA_LENTO: "approved",
        FINAL_RECUSA_LENTO: "declined",
        "9999": "declined",  # qualquer outro final recusa
        "0000": "declined",
    }
    for final, veredito in esperado.items():
        ref, resposta = _solicitar(url_do_gateway, final)
        assert resposta.status_code == 202, resposta.text
        corpo = resposta.json()
        assert corpo["referencia"] == ref
        assert corpo["resultado"] == "agendado"
        assert isinstance(corpo["atraso_ms"], int) and corpo["atraso_ms"] > 0
        registrada = _cobranca(url_do_gateway, ref)
        assert registrada is not None
        assert registrada["resultado"] == veredito, f"final {final}: {registrada}"


def test_gateway_atraso_segue_a_tabela_do_brief(url_do_gateway: str) -> None:
    """F3-C2: o atraso padrão segue a tabela — provado pelo `atraso_ms` do 202.

    Não dorme 40 s: o `202` já traz o atraso que o gateway vai usar. No modo rápido
    as faixas são as do brief divididas por 10; no modo normal, as próprias.
    """
    modo = _modo_do_gateway(url_do_gateway)
    assert modo in FAIXAS_POR_MODO, f"modo inesperado: {modo}"
    faixa_rapida, faixa_lenta = (
        FAIXAS_POR_MODO[modo]["rapido"],
        FAIXAS_POR_MODO[modo]["lento"],
    )

    _, resposta = _solicitar(url_do_gateway, FINAL_APROVA_RAPIDO)
    atraso_rapido = resposta.json()["atraso_ms"]
    assert faixa_rapida[0] <= atraso_rapido <= faixa_rapida[1], (
        f"0001: {atraso_rapido}ms fora de {faixa_rapida} (modo {modo})"
    )

    _, resposta = _solicitar(url_do_gateway, FINAL_APROVA_LENTO)
    atraso_lento = resposta.json()["atraso_ms"]
    assert faixa_lenta[0] <= atraso_lento <= faixa_lenta[1], (
        f"0003: {atraso_lento}ms fora de {faixa_lenta} (modo {modo})"
    )
    # A resposta é imediata: o atraso de 30–40 s não foi esperado.
    assert atraso_lento > atraso_rapido


def test_o_202_sai_antes_da_decisao(url_do_gateway: str) -> None:
    """F3-C3 (no gateway): o aceite é imediato; a decisão chega depois, por callback."""
    inicio = time.monotonic()
    ref, resposta = _solicitar(url_do_gateway, FINAL_APROVA_LENTO)
    decorrido = time.monotonic() - inicio
    assert resposta.status_code == 202
    # O cartão 0003 decide em 30–40 s (3–4 s no modo rápido); o 202 sai muito antes.
    assert decorrido < 2.0, f"o 202 demorou {decorrido:.2f}s"
    registrada = _cobranca(url_do_gateway, ref)
    assert registrada is not None and registrada["resultado"] == "approved"


# -------------------------------------------------- F3-C3 / F3-C8 validação


def test_validar_cartao_aceita_apenas_16_digitos() -> None:
    """F3-C8: só 16 dígitos numéricos passam; o resto é rejeitado antes do ingresso."""
    assert cliente.validar_cartao("4000000000000001") == "4000000000000001"
    assert cliente.validar_cartao("0000000000000000") == "0000000000000000"
    for invalido in (
        None,
        "",
        "123",
        "400000000000000",      # 15
        "40000000000000012",    # 17
        "40000000000000aa",     # não numérico
        "4000 0000 0000 0001",  # espaços
        "4000-0000-0000-0001",  # hífen
    ):
        assert cliente.validar_cartao(invalido) is None, invalido


def test_solicitar_cobranca_aciona_o_gateway(url_do_gateway: str) -> None:
    """F3-C3/E04: `solicitar_cobranca` leva a cobrança ao gateway, sem bloquear."""
    referencia = _nova_referencia()
    ingresso = cliente.Ingresso(
        id="tkt_" + uuid.uuid4().hex[:8],
        codigo=uuid.uuid4().hex[:8].upper(),
        evento_id="evt_teste",
        status="pending",
        canal="partner",
        preco_centavos=12345,
        final_cartao=FINAL_APROVA_RAPIDO,
        referencia_pagamento=referencia,
    )
    evento = cliente.Evento(
        id="evt_teste",
        organizador_id="usr_teste",
        nome="Evento F3",
        inicio=datetime.now(timezone.utc),
        local="Bar",
        lotacao=10,
        preco_centavos=12345,
        status="published",
    )
    cliente.solicitar_cobranca(ingresso, evento)

    # O envio é em thread de fundo: espera curta até a cobrança aparecer no gateway.
    registrada = _esperar_cobranca(url_do_gateway, referencia)
    assert registrada["final_cartao"] == FINAL_APROVA_RAPIDO
    assert registrada["valor_centavos"] == 12345
    assert registrada["resultado"] == "approved"


# ------------------------------------------- F3-C4 / F3-C5 / F3-C6 callback


def test_callback_aprova_ingresso_pendente(base_url: str, banco) -> None:
    """F3-C4: `approved` leva o ingresso `pending` para `confirmed` (R08)."""
    _, ingresso_id, referencia = _criar_ingresso(banco, status="pending")
    resposta = _callback(base_url, referencia, "approved")
    assert resposta.status_code == 200
    assert resposta.json()["resultado"] == "aplicado"
    linha = banco.um("select status, resposta_do_gateway_em from ingressos where id = %s", (ingresso_id,))
    assert linha["status"] == "confirmed"
    assert linha["resposta_do_gateway_em"] is not None


def test_callback_recusa_ingresso_pendente(base_url: str, banco) -> None:
    """F3-C4: `declined` leva o ingresso `pending` para `declined` (R08)."""
    _, ingresso_id, referencia = _criar_ingresso(banco, status="pending")
    resposta = _callback(base_url, referencia, "declined")
    assert resposta.status_code == 200
    assert resposta.json()["resultado"] == "aplicado"
    linha = banco.um("select status from ingressos where id = %s", (ingresso_id,))
    assert linha["status"] == "declined"


def test_callback_e_idempotente(base_url: str, banco) -> None:
    """F3-C5: aplicar o mesmo resultado (ou o contrário) de novo não muda nada (R08)."""
    _, ingresso_id, referencia = _criar_ingresso(banco, status="pending")

    primeira = _callback(base_url, referencia, "approved")
    assert primeira.json()["resultado"] == "aplicado"
    assert banco.um("select status from ingressos where id = %s", (ingresso_id,))["status"] == "confirmed"

    repetida = _callback(base_url, referencia, "approved")
    assert repetida.status_code == 200
    assert repetida.json()["resultado"] == "ignorado_status"

    contraria = _callback(base_url, referencia, "declined")
    assert contraria.json()["resultado"] == "ignorado_status"

    assert banco.um("select status from ingressos where id = %s", (ingresso_id,))["status"] == "confirmed"


def test_callback_nao_ressuscita_ingresso_cancelado(base_url: str, banco) -> None:
    """F3-C6 (mecanismo de R11): resposta tardia não muda ingresso já resolvido.

    Simula o que o cancelamento (F7) deixa: o ingresso `pending` vira `cancelled`.
    Quando a resposta do gateway chega depois, ela é no-op.
    """
    _, ingresso_id, referencia = _criar_ingresso(banco, status="cancelled")
    resposta = _callback(base_url, referencia, "approved")
    assert resposta.status_code == 200
    assert resposta.json()["resultado"] == "ignorado_status"
    assert banco.um("select status from ingressos where id = %s", (ingresso_id,))["status"] == "cancelled"


def test_callback_de_referencia_desconhecida(base_url: str) -> None:
    """Referência que não existe: 200 sem efeito (o gateway não deve repetir à toa)."""
    resposta = _callback(base_url, _nova_referencia(), "approved")
    assert resposta.status_code == 200
    assert resposta.json()["resultado"] == "nao_encontrado"


# --------------------------------------------------------------- F3-C7 modo


def test_modo_padrao_roda_sem_chave_real(url_do_gateway: str) -> None:
    """F3-C7: o gateway decide com cartão simulado, sem nenhuma chave de provedor."""
    saude = httpx.get(f"{url_do_gateway}/saude", timeout=10.0).json()
    assert saude["status"] == "ok"
    assert saude["modo"] in {"normal", "rapido"}

    ref, resposta = _solicitar(url_do_gateway, FINAL_APROVA_RAPIDO)
    assert resposta.status_code == 202
    assert _cobranca(url_do_gateway, ref)["resultado"] == "approved"


# ----------------------------------------- cross-feature, dependem de F4 (onda 2)
#
# Estas rotas ainda não existem na onda 1 (F1/F4 vêm depois). Elas são marcadas
# `integra`: só fazem sentido com a onda na main. Em vez de falhar por um 501/200 de
# rota ausente, checam a resposta e pulam — no ambiente completo elas rodam.


def _ou_pular(resposta: httpx.Response, esperados: tuple[int, ...], dependencia: str) -> None:
    if resposta.status_code not in esperados:
        pytest.skip(f"depende de {dependencia}: HTTP {resposta.status_code}")


def _organizador_logado(http: httpx.Client) -> httpx.Client:
    """Loga o organizador A; pula se F2 (contas) ainda não estiver na main."""
    from apoio import ORGANIZADOR_A, entrar

    try:
        entrar(http, *ORGANIZADOR_A)
    except AssertionError as exc:
        pytest.skip(f"depende de F2 (contas): {exc}")
    return http


def _evento_publicado(organizador: httpx.Client, **campos) -> str:
    from apoio import criar_evento, publicar

    try:
        evento = criar_evento(organizador, **campos)
    except AssertionError as exc:
        pytest.skip(f"depende de F1 (eventos): {exc}")
    resposta = publicar(organizador, evento)
    _ou_pular(resposta, (303,), "F1 (publicação)")
    return evento


@pytest.mark.integra
def test_x04_gateway_recebe_a_solicitacao_logo_apos_a_compra(
    http: httpx.Client, api: httpx.Client, banco
) -> None:
    """X04 (E04 F4→F3): após a compra, o ingresso está `pending` e com referência."""
    organizador = _organizador_logado(http)
    evento = _evento_publicado(organizador, lotacao=5, preco="10,00", nome="Cartoes X04")
    resposta = comprar_pela_api(api, evento, cartao=CARTAO_APROVA_LENTO)
    _ou_pular(resposta, (202,), "F4/F5 (compra)")
    ingresso_id = resposta.json()["ticketId"]
    linha = banco.um(
        "select status, referencia_pagamento from ingressos where id = %s", (ingresso_id,)
    )
    assert linha["status"] == "pending"
    assert linha["referencia_pagamento"]


@pytest.mark.integra
def test_x05_aprovado_sai_de_pending_para_confirmed(
    http: httpx.Client, api: httpx.Client, banco
) -> None:
    """X05 (E05 F3→F4): com `0001`, o ingresso confirma em até 5 s."""
    organizador = _organizador_logado(http)
    evento = _evento_publicado(organizador, lotacao=5, preco="100,00", nome="Cartoes X05")
    resposta = comprar_pela_api(api, evento, cartao=CARTAO_APROVA_RAPIDO)
    _ou_pular(resposta, (202,), "F4/F5 (compra)")
    ingresso_id = resposta.json()["ticketId"]

    def confirmou() -> bool:
        linha = banco.um("select status from ingressos where id = %s", (ingresso_id,))
        return linha["status"] == "confirmed"

    # A espera é folgada de propósito: quem mede o teto do critério não é o relógio do
    # teste — é o delta do banco, logo abaixo, que não tem a latência da sondagem.
    # (O gateway simulado sorteia o atraso do `0001` entre 2 s e 4,5 s; o teto desconta
    # a volta do callback.)
    esperar(confirmou, limite=15.0)

    # X05: da criação do ingresso (a compra) até a resposta do gateway ser registrada.
    # `criado_em` e `resposta_do_gateway_em` são `now()` do MESMO relógio (o do banco),
    # então o delta é a latência real, sem depender de quando o teste olhou.
    linha = banco.um(
        "select status, criado_em, resposta_do_gateway_em from ingressos where id = %s",
        (ingresso_id,),
    )
    assert linha["status"] == "confirmed"
    latencia = (linha["resposta_do_gateway_em"] - linha["criado_em"]).total_seconds()
    assert latencia <= 5.0, (
        f"X05: o ingresso confirmou em {latencia * 1000:.0f} ms,"
        " acima dos 5 000 ms do critério"
    )

    total = banco.um(
        "select count(*) as n from ingressos where evento_id = %s and status = 'confirmed'",
        (evento,),
    )
    assert total["n"] == 1


@pytest.mark.integra
@pytest.mark.lento
def test_x13_resposta_tardia_nao_tira_o_cancelado(
    http: httpx.Client, api: httpx.Client, banco
) -> None:
    """X13 (E13 F3→F7): recusa lenta (0004) após o cancelamento não muda o status."""
    organizador = _organizador_logado(http)
    evento = _evento_publicado(organizador, lotacao=5, preco="10,00", nome="Cartoes X13")
    resposta = comprar_pela_api(api, evento, cartao=CARTAO_RECUSA_LENTO)
    _ou_pular(resposta, (202,), "F4/F5 (compra)")
    ingresso_id = resposta.json()["ticketId"]

    cancelar = organizador.post(f"/organizador/eventos/{evento}/cancelar")
    _ou_pular(cancelar, (303,), "F7 (cancelamento)")

    time.sleep(45)  # o gateway (modo do brief) já respondeu
    linha = banco.um("select status from ingressos where id = %s", (ingresso_id,))
    assert linha["status"] == "cancelled"
