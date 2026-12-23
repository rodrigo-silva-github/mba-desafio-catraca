"""Atalhos usados pelos testes das features.

Nada aqui é mock: tudo fala HTTP com o produto de verdade ou lê o banco de verdade.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any, Callable

import httpx

# Credenciais da seed (README).
ORGANIZADOR_A = ("ana.organizadora@catraca.dev", "organizador123")
ORGANIZADOR_B = ("bruno.organizador@catraca.dev", "organizador123")
PARTICIPANTE = ("paula.participante@catraca.dev", "participante123")

CARTAO_APROVA_RAPIDO = "4000000000000001"
CARTAO_RECUSA_RAPIDO = "4000000000000002"
CARTAO_APROVA_LENTO = "4000000000000003"
CARTAO_RECUSA_LENTO = "4000000000000004"


# ------------------------------------------------------------------- tempo


def daqui_a(dias: int = 30, hora: int = 21) -> datetime:
    momento = datetime.now() + timedelta(days=dias)
    return momento.replace(hour=hora, minute=0, second=0, microsecond=0)


def no_formulario(momento: datetime) -> str:
    """O formato do <input type="datetime-local">: AAAA-MM-DDTHH:MM."""
    return momento.strftime("%Y-%m-%dT%H:%M")


def inicio_padrao() -> str:
    return no_formulario(daqui_a())


# --------------------------------------------------------------- navegação


def entrar(http: httpx.Client, email: str, senha: str) -> httpx.Response:
    resposta = http.post("/entrar", data={"email": email, "senha": senha})
    assert resposta.status_code == 303, f"login falhou: {resposta.status_code} {resposta.text[:300]}"
    return resposta


def criar_conta(http: httpx.Client, nome: str, email: str, senha: str) -> httpx.Response:
    return http.post("/criar-conta", data={"nome": nome, "email": email, "senha": senha})


def local_de(resposta: httpx.Response) -> str:
    assert resposta.status_code == 303, (
        f"esperava 303, veio {resposta.status_code}: {resposta.text[:300]}"
    )
    return resposta.headers["location"]


def id_no_local(destino: str) -> str:
    return destino.split("/organizador/eventos/")[1].split("?")[0]


# ------------------------------------------------------------------ eventos


def criar_evento(
    http: httpx.Client,
    *,
    nome: str = "Jazz no Porão",
    inicio: str | None = None,
    local: str = "Bar do Zé",
    lotacao: int = 10,
    preco: str = "100,00",
) -> str:
    """Cria o evento pela tela do organizador e devolve o id."""
    resposta = http.post(
        "/organizador/eventos",
        data={
            "nome": nome,
            "inicio": inicio if inicio is not None else inicio_padrao(),
            "local": local,
            "lotacao": str(lotacao),
            "preco": preco,
        },
    )
    return id_no_local(local_de(resposta))


def publicar(http: httpx.Client, evento_id: str) -> httpx.Response:
    return http.post(f"/organizador/eventos/{evento_id}/publicar")


def criar_e_publicar(http: httpx.Client, **campos) -> str:
    evento_id = criar_evento(http, **campos)
    resposta = publicar(http, evento_id)
    assert resposta.status_code == 303, resposta.text[:300]
    return evento_id


def editar(
    http: httpx.Client,
    evento_id: str,
    *,
    nome: str | None = None,
    inicio: str | None = None,
    local: str | None = None,
    lotacao: int | None = None,
    preco: str | None = None,
) -> httpx.Response:
    return http.post(
        f"/organizador/eventos/{evento_id}/editar",
        data={
            "nome": nome or "Jazz no Porão",
            "inicio": inicio if inicio is not None else inicio_padrao(),
            "local": local or "Bar do Zé",
            "lotacao": str(lotacao) if lotacao is not None else "10",
            "preco": preco or "100,00",
        },
    )


# -------------------------------------------------------------- ingressos


def comprar_pela_api(
    api: httpx.Client,
    evento_id: str,
    *,
    cartao: str = CARTAO_APROVA_RAPIDO,
    email: str = "comprador@example.com",
) -> httpx.Response:
    return api.post(
        f"/api/partner/events/{evento_id}/purchases",
        json={"buyerEmail": email, "cardNumber": cartao},
    )


def consultar_ingresso(api: httpx.Client, ingresso_id: str) -> dict[str, Any]:
    resposta = api.get(f"/api/partner/tickets/{ingresso_id}")
    assert resposta.status_code == 200, resposta.text[:300]
    return resposta.json()


def esperar_status(
    api: httpx.Client,
    ingresso_id: str,
    alvo: str | tuple[str, ...],
    limite: float = 25.0,
) -> dict[str, Any]:
    """Espera o ingresso chegar a um dos status pedidos (o gateway é assíncrono)."""
    alvos = (alvo,) if isinstance(alvo, str) else alvo
    fim = time.monotonic() + limite
    ultimo: dict[str, Any] = {}
    while time.monotonic() < fim:
        ultimo = consultar_ingresso(api, ingresso_id)
        if ultimo["status"] in alvos:
            return ultimo
        time.sleep(0.25)
    raise AssertionError(f"ingresso {ingresso_id} não chegou a {alvos} em {limite}s: {ultimo}")


def esperar(condicao: Callable[[], bool], limite: float = 25.0, intervalo: float = 0.25) -> None:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(intervalo)
    raise AssertionError(f"condição não ficou verdadeira em {limite}s")


def ingressos_do_evento(consultar, evento_id: str) -> list[dict[str, Any]]:
    """Linhas de `ingressos` do evento, direto do banco (via fixture `banco`)."""
    return consultar(
        "select id, codigo, status, canal, preco_centavos, check_in_em, referencia_pagamento"
        "  from ingressos where evento_id = %s order by criado_em",
        (evento_id,),
    )
