"""F7 — Cancelamento do evento (R11): F7-C1..F7-C4 e X11, X12, X13, X14, X17.

Tudo contra o ambiente de verdade, pela rede do compose (HTTP + banco), como manda o
AGENTS.md — nada de mock. Para montar os cenários de status, os ingressos são semeados
direto no banco (a fixture `banco`), exceto no X13, que compra de VERDADE pela API de
parceiros para que a resposta tardia do gateway seja a real.

Os itens que só fecham com F8 (X17) vêm marcados `integra`: no worktree em que F8 ainda
é esqueleto, o painel não é renderizado e o teste pula; na onda integrada ele roda.

X13 é `lento` porque espera a resposta do gateway de verdade (~3–4 s com
`GATEWAY_SPEED=rapido`, ~30–40 s no modo padrão do avaliador).
"""

from __future__ import annotations

import time
import uuid

import httpx
import pytest

from apoio import (
    CARTAO_APROVA_RAPIDO,
    CARTAO_RECUSA_LENTO,
    ORGANIZADOR_A,
    ORGANIZADOR_B,
    comprar_pela_api,
    criar_e_publicar,
    criar_evento,
    entrar,
    esperar,
)

# ------------------------------------------------------------------ utilidades


def cliente(base_url: str) -> httpx.Client:
    """Navegador sem seguir redirecionamento: deixa ler o 303 e o Location."""
    return httpx.Client(base_url=base_url, follow_redirects=False, timeout=30.0)


def _nome(prefixo: str) -> str:
    return f"{prefixo} {uuid.uuid4().hex[:6]}"


def _cancelar(organizador: httpx.Client, evento_id: str) -> httpx.Response:
    return organizador.post(f"/organizador/eventos/{evento_id}/cancelar")


def _seed_ingresso(
    banco,
    evento_id: str,
    status: str,
    *,
    preco_centavos: int = 10000,
    canal: str = "partner",
    check_in_em: str | None = None,
) -> tuple[str, str, str]:
    """Insere um ingresso num status qualquer, direto no banco. Devolve (id, código, ref)."""
    ingresso_id = "tkt_" + uuid.uuid4().hex[:8]
    codigo = uuid.uuid4().hex[:8].upper()
    referencia = "cob_" + uuid.uuid4().hex[:12]
    banco.executar(
        """
        insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos,
                               referencia_pagamento, check_in_em)
        values (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (ingresso_id, codigo, evento_id, status, canal, preco_centavos, referencia, check_in_em),
    )
    return ingresso_id, codigo, referencia


def _contagem_por_status(banco, evento_id: str) -> dict[str, int]:
    linhas = banco(
        "select status, count(*) as n from ingressos where evento_id = %s group by status",
        (evento_id,),
    )
    return {linha["status"]: linha["n"] for linha in linhas}


def _status_do_evento(banco, evento_id: str) -> str:
    return banco.um("select status from eventos where id = %s", (evento_id,))["status"]


def _modo_do_gateway(url_do_gateway: str) -> str:
    return httpx.get(f"{url_do_gateway}/saude", timeout=10.0).json()["modo"]


def _cobranca_do_gateway(url_do_gateway: str, referencia: str) -> dict | None:
    for item in httpx.get(f"{url_do_gateway}/cobrancas", timeout=10.0).json():
        if item["referencia"] == referencia:
            return item
    return None


# --------------------------------------------------------------- F7-C1 (R11)


def test_f7_c1_cancelar_tira_da_vitrine_e_da_api_e_nao_vende(base_url: str, api, banco) -> None:
    nome = _nome("Jazz F7C1")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")
        _seed_ingresso(banco, evento, "confirmed")

        # antes: publicado aparece na vitrine e na API
        assert nome in httpx.get(f"{base_url}/", timeout=10.0).text
        assert any(item["id"] == evento for item in api.get("/api/partner/events").json())

        cancelar = _cancelar(organizador, evento)
        assert cancelar.status_code == 303, cancelar.text[:300]
        assert cancelar.headers["location"].startswith(f"/organizador/eventos/{evento}")

    # depois: sai da vitrine e da API de parceiros (R02, R11)
    assert nome not in httpx.get(f"{base_url}/", timeout=10.0).text
    listagem = api.get("/api/partner/events").json()
    assert all(item["id"] != evento for item in listagem), "o cancelado some da API (F5-C1)"

    # e não vende mais: a API responde 404 event_not_available (R11, F7-C1)
    compra = comprar_pela_api(api, evento, cartao=CARTAO_APROVA_RAPIDO)
    assert compra.status_code == 404, compra.text[:300]
    assert compra.json() == {"error": "event_not_available"}

    # a vitrine também não oferece mais a compra do evento
    assert _status_do_evento(banco, evento) == "cancelled"


# --------------------------------------------------------------- F7-C2 (R11)


def test_f7_c2_confirmados_estornam_pendentes_cancelam_em_menos_de_10s(base_url: str, banco) -> None:
    nome = _nome("Jazz F7C2")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")
        _seed_ingresso(banco, evento, "confirmed")
        _seed_ingresso(banco, evento, "pending")

        inicio = time.monotonic()
        cancelar = _cancelar(organizador, evento)
        decorrido = time.monotonic() - inicio
        assert cancelar.status_code == 303, cancelar.text[:300]

    # "em até 10 segundos" é teto: a transição é síncrona no request (bem menos que isso).
    assert decorrido < 10.0, f"levou {decorrido:.2f}s"

    contagem = _contagem_por_status(banco, evento)
    assert contagem.get("refunded") == 1, "confirmado vira estornado (R11)"
    assert contagem.get("cancelled") == 1, "pendente vira cancelado (R11)"
    assert contagem.get("confirmed", 0) == 0
    assert contagem.get("pending", 0) == 0

    linha = banco.um("select status, cancelado_em from eventos where id = %s", (evento,))
    assert linha["status"] == "cancelled"
    assert linha["cancelado_em"] is not None


# --------------------------------------------------------------- F7-C3 (R11)


def test_f7_c3_irreversivel_nao_edita_nem_republica(base_url: str, banco) -> None:
    nome = _nome("Jazz F7C3")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")
        _seed_ingresso(banco, evento, "confirmed")

        assert _cancelar(organizador, evento).status_code == 303

        # editar é recusado e não altera nada
        recusa_edicao = organizador.post(
            f"/organizador/eventos/{evento}/editar",
            data={
                "nome": "Novo nome",
                "inicio": "2030-01-01T21:00",
                "local": "Outro",
                "lotacao": "5",
                "preco": "100,00",
            },
        )
        assert recusa_edicao.status_code == 400, recusa_edicao.text[:300]

        # republicar é recusado
        recusa_publicacao = organizador.post(f"/organizador/eventos/{evento}/publicar")
        assert recusa_publicacao.status_code == 400, recusa_publicacao.text[:300]

        # cancelar de novo também é recusado
        recusa_repeticao = _cancelar(organizador, evento)
        assert recusa_repeticao.status_code != 303, recusa_repeticao.text[:300]

        pagina = organizador.get(f"/organizador/eventos/{evento}")
        assert pagina.status_code == 200

    linha = banco.um("select status, nome from eventos where id = %s", (evento,))
    assert linha["status"] == "cancelled", "permanece cancelado (R11)"
    assert linha["nome"] == nome, "o evento cancelado não foi editado"

    # na tela: o botão de cancelar some e a situação do cancelamento aparece (R11 observável)
    assert "Cancelar evento" not in pagina.text
    assert 'data-cancelamento="confirmado"' in pagina.text
    assert "Cancelado" in pagina.text


# --------------------------------------------------------------- F7-C4 (R13)


def test_f7_c4_so_o_dono_cancela(base_url: str, banco) -> None:
    nome = _nome("Jazz F7C4")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")

    with cliente(base_url) as outro:
        entrar(outro, *ORGANIZADOR_B)
        recusa = _cancelar(outro, evento)
        assert recusa.status_code == 404, recusa.text[:300]

    assert _status_do_evento(banco, evento) == "published", "o evento de A segue publicado"


# -------------------------------------------------------------------- X11 (E11)


def test_x11_so_evento_publicado_pode_ser_cancelado(base_url: str, api, banco) -> None:
    """X11 (E11 F1->F7): só `published` cancela; `draft` é recusado e continua draft."""
    nome = _nome("Rascunho X11")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        rascunho = criar_evento(organizador, nome=nome, lotacao=5, preco="100,00")

        recusa = _cancelar(organizador, rascunho)
        assert recusa.status_code != 303, recusa.text[:300]

    assert _status_do_evento(banco, rascunho) == "draft", "rascunho não vira cancelado"
    # rascunho nunca esteve, nem fica, na vitrine/API
    assert nome not in httpx.get(f"{base_url}/", timeout=10.0).text
    assert all(item["id"] != rascunho for item in api.get("/api/partner/events").json())


# -------------------------------------------------------------------- X12 (E12)


def test_x12_transicao_exata_dos_ingressos(base_url: str, banco) -> None:
    """X12 (E12 F4->F7): só confirmed->refunded e pending->cancelled; o resto fica.

    Inclui um ingresso `declined` (não muda), um já `refunded`/`cancelled` (não é
    reescrito) e um confirmado que passou pelo check-in (vira refunded com o
    check-in preservado). E um ingresso de OUTRO evento não é tocado.
    """
    nome = _nome("Jazz X12")
    outro = _nome("Jazz X12 outro")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=8, preco="100,00")
        evento_vizinho = criar_e_publicar(organizador, nome=outro, lotacao=3, preco="100,00")

        _seed_ingresso(banco, evento, "confirmed")
        _seed_ingresso(banco, evento, "confirmed")
        _, _, _ = _seed_ingresso(banco, evento, "confirmed", check_in_em="now()")
        _seed_ingresso(banco, evento, "pending")
        _seed_ingresso(banco, evento, "declined")
        _seed_ingresso(banco, evento, "cancelled")
        _seed_ingresso(banco, evento, "refunded")
        # ingresso de outro evento, que NÃO pode ser afetado
        _seed_ingresso(banco, evento_vizinho, "confirmed")

        assert _cancelar(organizador, evento).status_code == 303

    contagem = _contagem_por_status(banco, evento)
    assert contagem == {"refunded": 4, "cancelled": 2, "declined": 1}, contagem

    # o check-in do confirmado que virou estornado permanece registrado (não é status)
    usado = banco(
        "select check_in_em from ingressos where evento_id = %s and status = 'refunded' and check_in_em is not null",
        (evento,),
    )
    assert len(usado) == 1 and usado[0]["check_in_em"] is not None

    # o ingresso do evento vizinho não foi tocado
    assert _contagem_por_status(banco, evento_vizinho) == {"confirmed": 1}


# -------------------------------------------------------------------- X13 (E13)


@pytest.mark.lento
def test_x13_resposta_tardia_do_gateway_nao_tira_o_cancelado(
    base_url: str, api, banco, url_do_gateway: str
) -> None:
    """X13 (E13 F3->F7): a recusa lenta (0004) que chega DEPOIS do cancelamento não muda nada.

    A compra é de verdade: o gateway simulado decide por callback, no atraso do brief.
    O ingresso nasce `pending`; o evento é cancelado logo em seguida, o que o torna
    `cancelled`; quando a resposta "recusado" chega, `aplicar_resultado` (F3) só olha o
    que está `pending` — não sobra nenhum — e o ingresso continua `cancelled` (R11).
    """
    nome = _nome("Jazz X13")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")

        compra = comprar_pela_api(api, evento, cartao=CARTAO_RECUSA_LENTO)
        assert compra.status_code == 202, compra.text[:300]
        ingresso_id = compra.json()["ticketId"]

        # o ingresso nasce pendente (R06); a decisão do gateway é atrasada
        nasceu = banco.um(
            "select status, referencia_pagamento from ingressos where id = %s", (ingresso_id,)
        )
        assert nasceu["status"] == "pending"
        referencia = nasceu["referencia_pagamento"]

        # cancela ANTES da resposta do gateway
        assert _cancelar(organizador, evento).status_code == 303
        assert (
            banco.um("select status from ingressos where id = %s", (ingresso_id,))["status"]
            == "cancelled"
        ), "o pendente virou cancelado no ato do cancelamento"

    # espera o gateway de verdade responder (a resposta é a RECUSA tardia)
    modo = _modo_do_gateway(url_do_gateway)
    limite = 45.0 if modo == "normal" else 15.0
    esperar(
        lambda: banco.um(
            "select resposta_do_gateway_em from ingressos where id = %s", (ingresso_id,)
        )["resposta_do_gateway_em"]
        is not None,
        limite=limite,
    )

    # o veredito tardio foi mesmo "declined" e foi ENTREGUE ao produto — o resultado
    # sozinho só diz que a decisão existia no gateway; quem prova a entrega é o
    # `entregue`, que o gateway marca quando o callback volta com 2xx.
    def entregue() -> bool:
        atual = _cobranca_do_gateway(url_do_gateway, referencia)
        return atual is not None and atual.get("entregue") is True

    esperar(entregue, limite=10.0)
    cobranca = _cobranca_do_gateway(url_do_gateway, referencia)
    assert cobranca is not None and cobranca["resultado"] == "declined", cobranca
    assert cobranca["entregue_em"] is not None, cobranca

    # ...e ainda assim o ingresso NÃO ressuscita: continua cancelado (R11/X13)
    assert (
        banco.um("select status from ingressos where id = %s", (ingresso_id,))["status"]
        == "cancelled"
    ), "a resposta tardia do gateway não pode tirar o cancelado"


# -------------------------------------------------------------------- X14 (E14)


def test_x14_organizador_b_nao_cancela_evento_de_a(base_url: str, api, banco) -> None:
    """X14 (E14 F2->F7): B recebe recusa e o evento de A continua publicado."""
    nome = _nome("Jazz X14")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")

    with cliente(base_url) as outro:
        entrar(outro, *ORGANIZADOR_B)
        recusa = _cancelar(outro, evento)
        assert recusa.status_code == 404, recusa.text[:300]
        assert nome not in recusa.text, "a recusa não vaza o nome do evento (R13)"

    assert _status_do_evento(banco, evento) == "published"
    assert any(item["id"] == evento for item in api.get("/api/partner/events").json())


# ---------------------------------------------------------- X17 (E17, com F8)


@pytest.mark.integra
def test_x17_painel_mostra_estornados_e_vagas_zero(base_url: str, banco) -> None:
    """X17 (E17 F7->F8): no evento cancelado, Estornados = confirmados de antes; Vagas 0.

    Depende de F8 (painel), que roda na mesma onda; sem ele o bloco não é renderizado
    e o teste pula.
    """
    nome = _nome("Jazz X17")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")
        _seed_ingresso(banco, evento, "confirmed")
        _seed_ingresso(banco, evento, "confirmed")
        _seed_ingresso(banco, evento, "pending")

        assert _cancelar(organizador, evento).status_code == 303

        pagina = organizador.get(f"/organizador/eventos/{evento}")
        assert pagina.status_code == 200

    if "Estornados" not in pagina.text:
        pytest.skip("depende de F8 (painel)")

    assert 'data-painel="estornados">2<' in pagina.text, "estornados = confirmados de antes"
    assert 'data-painel="vagas-disponiveis">0<' in pagina.text, "vagas disponíveis 0 (R05)"
