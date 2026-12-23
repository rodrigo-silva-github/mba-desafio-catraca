"""F5 — API de parceiros: o contrato fixo, exercitado por HTTP (F5-C1..C6, X06, X07).

Tudo contra o produto de verdade, pela rede do compose (HTTP + banco), como manda o
AGENTS.md — nada de mock. O contrato é conferido por um cliente que fala a API como o
avaliador falaria: `curl`, com e sem `X-Api-Key`.

Os itens que só fecham quando F6 (check-in) entrar na main vêm marcados `integra`.
"""

from __future__ import annotations

import uuid
from datetime import datetime

import httpx
import pytest

from apoio import (
    CARTAO_APROVA_RAPIDO,
    CARTAO_RECUSA_LENTO,
    ORGANIZADOR_A,
    PARTICIPANTE,
    criar_evento,
    entrar,
    esperar,
    publicar,
)

CINCO_CHAVES = {"id", "name", "startsAt", "priceCents", "availableSeats"}


# ------------------------------------------------------------------ utilidades


def _nome(prefixo: str) -> str:
    return f"{prefixo} {uuid.uuid4().hex[:6]}"


def cliente(base_url: str) -> httpx.Client:
    return httpx.Client(base_url=base_url, follow_redirects=False, timeout=30.0)


def _rascunho(organizador: httpx.Client, **campos) -> str:
    """Cria um evento SEM publicar e devolve o id (ele fica `draft`)."""
    return criar_evento(organizador, **campos)


def _publicado(organizador: httpx.Client, **campos) -> str:
    """Cria e publica um evento; devolve o id."""
    evento_id = criar_evento(organizador, **campos)
    assert publicar(organizador, evento_id).status_code == 303
    return evento_id


def _listagem(api: httpx.Client) -> list[dict]:
    resposta = api.get("/api/partner/events")
    assert resposta.status_code == 200, resposta.text[:300]
    corpo = resposta.json()
    assert isinstance(corpo, list), "a listagem é um array JSON no topo, não um envelope"
    return corpo


def _item(listagem: list[dict], evento_id: str) -> dict:
    return next(item for item in listagem if item["id"] == evento_id)


# ------------------------------------------------------------- F5-C5 (brief) 401


def test_f5_c5_sem_chave_e_chave_errada_401_nas_tres_rotas(api_sem_chave) -> None:
    """Sem cabeçalho ou com chave inválida: 401 unauthorized nas TRÊS rotas."""
    rotas = [
        ("GET", "/api/partner/events", None),
        ("POST", "/api/partner/events/evt_qualquer/purchases", {"buyerEmail": "a@b.com", "cardNumber": CARTAO_APROVA_RAPIDO}),
        ("GET", "/api/partner/tickets/tkt_qualquer", None),
    ]
    for metodo, rota, corpo in rotas:
        # (1) sem o cabeçalho
        resposta = api_sem_chave.request(metodo, rota, json=corpo)
        assert resposta.status_code == 401, f"{metodo} {rota} sem chave: {resposta.status_code}"
        assert resposta.json() == {"error": "unauthorized"}

        # (2) com chave errada
        resposta = api_sem_chave.request(metodo, rota, json=corpo, headers={"X-Api-Key": "chave-errada"})
        assert resposta.status_code == 401, f"{metodo} {rota} chave errada: {resposta.status_code}"
        assert resposta.json() == {"error": "unauthorized"}


def test_f5_c5_a_chave_vem_antes_do_corpo(api_sem_chave) -> None:
    """O POST sem chave responde 401 mesmo com corpo válido: a chave vence o corpo."""
    resposta = api_sem_chave.post(
        "/api/partner/events/evt_inexistente/purchases",
        json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert resposta.status_code == 401
    assert resposta.json() == {"error": "unauthorized"}


# ------------------------------------------------------- F5-C1 / X06 (R02, R05)


def test_f5_c1_listagem_e_array_com_cinco_chaves_so_publicados(base_url, api, banco, organizador_a) -> None:
    nome_pub = _nome("Publicado F5C1")
    nome_draft = _nome("Rascunho F5C1")
    publicado = _publicado(organizador_a, nome=nome_pub, lotacao=3, preco="100,00")
    rascunho = _rascunho(organizador_a, nome=nome_draft, lotacao=3, preco="100,00")

    listagem = _listagem(api)

    ids = {item["id"] for item in listagem}
    assert publicado in ids, "evento publicado aparece na API (R02)"
    assert rascunho not in ids, "rascunho NÃO aparece na API (R02, X06)"

    item = _item(listagem, publicado)
    assert set(item.keys()) == CINCO_CHAVES, f"chaves exatas: {set(item.keys())}"
    assert item["name"] == nome_pub
    assert item["priceCents"] == 10000
    assert isinstance(item["availableSeats"], int)
    assert item["availableSeats"] == 3, "availableSeats = lotação (nada ocupado) (R05)"

    # `startsAt` é uma string ISO-8601 COM offset explícito.
    assert isinstance(item["startsAt"], str)
    momento = datetime.fromisoformat(item["startsAt"])
    assert momento.tzinfo is not None, "startsAt traz offset explícito"
    assert item["startsAt"] != item["startsAt"].rstrip("0123456789"), "tem hora"


def test_f5_c1_evento_cancelado_sai_da_listagem(base_url, api, banco, organizador_a) -> None:
    nome = _nome("Vai cancelar F5C1")
    evento = _publicado(organizador_a, nome=nome, lotacao=3, preco="100,00")
    assert evento in {item["id"] for item in _listagem(api)}

    # F7 (cancelamento) ainda não está na main: aplicamos o efeito direto no banco.
    banco.executar("update eventos set status = 'cancelled', cancelado_em = now() where id = %s", (evento,))
    assert evento not in {item["id"] for item in _listagem(api)}, "cancelado sai da listagem (R02)"


# --------------------------------------------------------------- F5-C2 / X06 (R06)


def test_f5_c2_compra_responde_202_com_os_tres_campos(base_url, api, banco, organizador_a) -> None:
    evento = _publicado(organizador_a, nome=_nome("Compra F5C2"), lotacao=2, preco="100,00")

    resposta = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert resposta.status_code == 202, resposta.text[:300]
    corpo = resposta.json()
    assert set(corpo.keys()) == {"ticketId", "code", "status"}
    assert corpo["ticketId"].startswith("tkt_")
    assert len(corpo["code"]) == 8, "o código tem 8 caracteres (R09)"
    assert corpo["status"] == "pending", "a compra nasce pendente (R06)"

    linha = banco.um("select status, canal, comprador_email, comprador_usuario_id from ingressos where id = %s", (corpo["ticketId"],))
    assert linha["status"] == "pending"
    assert linha["canal"] == "partner"
    assert linha["comprador_email"] == "ana@example.com"
    assert linha["comprador_usuario_id"] is None, "compra da API não vincula participante"


# --------------------------------------------------------- F5-C3 / X07 ordem


def test_f5_c3_corpo_invalido_e_422_antes_de_resolver_o_evento(api) -> None:
    """422 invalid_request: campo faltando, e-mail malformado e cartão curto.

    Um corpo inválido apontando para um evento inexistente devolve 422 — prova que o
    corpo é validado ANTES de resolver o evento (a ordem manda).
    """
    casos = [
        {"buyerEmail": "ana@example.com"},                        # falta cardNumber
        {"cardNumber": CARTAO_APROVA_RAPIDO},                     # falta buyerEmail
        {"buyerEmail": "sem-arroba", "cardNumber": CARTAO_APROVA_RAPIDO},  # e-mail malformado
        {"buyerEmail": "ana@example.com", "cardNumber": "123"},   # cartão fora de 16 dígitos
    ]
    for corpo in casos:
        # evento inexistente de propósito: o 422 tem de vencer o 404
        resposta = api.post("/api/partner/events/evt_naoexiste/purchases", json=corpo)
        assert resposta.status_code == 422, f"{corpo}: {resposta.status_code}"
        assert resposta.json() == {"error": "invalid_request"}


def test_f5_c3_evento_indisponivel_e_404(base_url, api, banco, organizador_a) -> None:
    """404 event_not_available: evento inexistente, em rascunho ou cancelado."""
    draft = _rascunho(organizador_a, nome=_nome("Draft F5C3"), lotacao=3, preco="100,00")
    cancelado = _publicado(organizador_a, nome=_nome("Cancelado F5C3"), lotacao=3, preco="100,00")
    banco.executar("update eventos set status = 'cancelled', cancelado_em = now() where id = %s", (cancelado,))

    for evento_id in ("evt_naoexiste", draft, cancelado):
        resposta = api.post(
            f"/api/partner/events/{evento_id}/purchases",
            json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
        )
        assert resposta.status_code == 404, f"{evento_id}: {resposta.status_code}"
        assert resposta.json() == {"error": "event_not_available"}


def test_f5_c3_sem_vaga_e_409(base_url, api, banco, organizador_a) -> None:
    """409 sold_out: evento publicado lotado (o pendente já ocupa a vaga)."""
    evento = _publicado(organizador_a, nome=_nome("Lotado F5C3"), lotacao=1, preco="100,00")

    primeira = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert primeira.status_code == 202, primeira.text[:300]

    segunda = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert segunda.status_code == 409
    assert segunda.json() == {"error": "sold_out"}
    assert banco.um("select count(*) as n from ingressos where evento_id = %s", (evento,))["n"] == 1


# ------------------------------------------------------------ F5-C4 (R09) consulta


def test_f5_c4_ingresso_de_qualquer_canal_e_inexistente_da_404(base_url, api, banco, organizador_a) -> None:
    """A consulta vale para ingresso da vitrine (canal web) e da própria API (R09)."""
    evento = _publicado(organizador_a, nome=_nome("Consulta F5C4"), lotacao=3, preco="10,00")

    # (a) compra pela VITRINE, com o participante da seed.
    with cliente(base_url) as participante:
        entrar(participante, *PARTICIPANTE)
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
        ).status_code == 303
    ticket_da_vitrine = banco.um("select id from ingressos where evento_id = %s", (evento,))["id"]

    # (b) compra pela API.
    resposta = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert resposta.status_code == 202
    ticket_da_api = resposta.json()["ticketId"]

    for ticket_id in (ticket_da_vitrine, ticket_da_api):
        consulta = api.get(f"/api/partner/tickets/{ticket_id}")
        assert consulta.status_code == 200, consulta.text[:300]
        corpo = consulta.json()
        assert set(corpo.keys()) == {"ticketId", "code", "eventId", "status", "checkedIn"}
        assert corpo["ticketId"] == ticket_id
        assert corpo["eventId"] == evento
        assert corpo["status"] in {"pending", "confirmed", "declined", "cancelled", "refunded"}
        assert corpo["checkedIn"] is False
        assert "statusLabel" not in corpo, "statusLabel é só de tela; a API não o expõe"

    inexistente = api.get("/api/partner/tickets/tkt_inexistente")
    assert inexistente.status_code == 404
    assert inexistente.json() == {"error": "ticket_not_found"}


# --------------------------------------------------------------- X06 (E06 F1->F5)


def test_x06_rascunho_fora_e_publicado_aparece_com_available_seats(base_url, api, organizador_a) -> None:
    nome = _nome("X06")
    evento = _rascunho(organizador_a, nome=nome, lotacao=4, preco="100,00")

    assert evento not in {item["id"] for item in _listagem(api)}, "rascunho fora da API"

    assert publicar(organizador_a, evento).status_code == 303
    item = _item(_listagem(api), evento)
    assert item["name"] == nome
    assert item["availableSeats"] == 4, "availableSeats = R05 (lotação − pendentes − confirmados)"


# --------------------------------------------------------------- X07 (E07 F4->F5)


def test_x07_compra_pela_api_consome_uma_vaga(base_url, api, organizador_a) -> None:
    evento = _publicado(organizador_a, nome=_nome("X07"), lotacao=3, preco="10,00")

    antes = _item(_listagem(api), evento)["availableSeats"]
    assert antes == 3

    compra = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "x@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert compra.status_code == 202, compra.text[:300]

    depois = _item(_listagem(api), evento)["availableSeats"]
    assert depois == antes - 1, "a compra pela API ocupa vaga já na criação pendente"


# ------------------------------------------------ checkedIn: só com F6 na main (integra)


@pytest.mark.integra
def test_checked_in_reflete_o_check_in(base_url, api, banco, organizador_a) -> None:
    """`checkedIn` reflete `check_in_em` — fecha quando o check-in (F6) estiver na main."""
    evento = _publicado(organizador_a, nome=_nome("Checkin"), lotacao=3, preco="10,00")
    resposta = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "ana@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    assert resposta.status_code == 202
    ticket_id = resposta.json()["ticketId"]
    codigo = resposta.json()["code"]

    esperar(
        lambda: banco.um("select status from ingressos where id = %s", (ticket_id,))["status"] == "confirmed",
        limite=15.0,
    )

    checkin = organizador_a.post(f"/organizador/eventos/{evento}/check-in", data={"codigo": codigo})
    if checkin.status_code not in (303, 200):
        pytest.skip(f"depende de F6 (check-in): HTTP {checkin.status_code}")

    corpo = api.get(f"/api/partner/tickets/{ticket_id}").json()
    assert corpo["checkedIn"] is True
