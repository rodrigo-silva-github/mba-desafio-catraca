"""F5 — API de parceiros: contrato FIXO, conferido por curl pelo avaliador.

Nada aqui é decisão de design: os campos, os status HTTP e os códigos de erro são do
brief. A ordem de validação também é:

    X-Api-Key  ->  401 {"error":"unauthorized"}
    corpo      ->  422 {"error":"invalid_request"}
    evento     ->  404 {"error":"event_not_available"}
    vaga       ->  409 {"error":"sold_out"}

O corpo de erro é sempre `{"error": "<codigo>"}`, com essas strings exatas.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Request

from ...config import CONFIG
from ...dominio.erros import ChaveInvalida, NaoImplementado

roteador = APIRouter(prefix="/api/partner", tags=["parceiros"])

RESPOSTA_NAO_AUTORIZADO = {"error": "unauthorized"}
RESPOSTA_ERRO_DE_CORPO = {"error": "invalid_request"}
RESPOSTA_EVENTO_INDISPONIVEL = {"error": "event_not_available"}
RESPOSTA_ESGOTADO = {"error": "sold_out"}
RESPOSTA_INGRESSO_NAO_ENCONTRADO = {"error": "ticket_not_found"}


def exigir_chave(x_api_key: str | None = Header(default=None, alias="X-Api-Key")) -> None:
    """Chave de parceiro do ambiente (`CONFIG.partner_api_key`), no cabeçalho X-Api-Key.

    Sem cabeçalho ou com chave diferente: 401 com `{"error":"unauthorized"}` — nas
    TRÊS rotas, e antes de qualquer outra verificação.
    """
    if not x_api_key or x_api_key != CONFIG.partner_api_key:
        raise ChaveInvalida("Chave de parceiro ausente ou inválida.")


# Todas as rotas da API de parceiros exigem a chave. Como dependência de rota, ela roda
# ANTES do corpo e antes de qualquer acesso ao banco: é o que garante o 401 primeiro.
EXIGE_CHAVE = [Depends(exigir_chave)]


@roteador.get("/events", dependencies=EXIGE_CHAVE)
def listar_eventos(request: Request):
    """GET /api/partner/events -> 200 com os eventos publicados e não cancelados (R02).

    A resposta é um **array JSON no topo** (não um objeto com uma chave `events`).
    Cada item, exatamente estas cinco chaves:

        [{ "id": "evt_8f2k", "name": "Jazz no Porão",
           "startsAt": "2026-12-05T21:00:00-03:00",
           "priceCents": 10000, "availableSeats": 2 }]

    `availableSeats` é o número de R05 — o mesmo que a vitrine mostra. `startsAt` sai
    no fuso do produto (`America/Sao_Paulo`), com o offset explícito.
    """
    raise NaoImplementado("F5: listar_eventos")


@roteador.post("/events/{evento_id}/purchases", dependencies=EXIGE_CHAVE)
def comprar(request: Request, evento_id: str):
    """POST /api/partner/events/{eventId}/purchases -> 202.

    Corpo: `{"buyerEmail": "ana@example.com", "cardNumber": "4000000000000001"}`.
    Resposta: `{"ticketId": "tkt_51xq", "code": "K7Q2M9XA", "status": "pending"}`.

    Ordem de validação (depois da chave):
    1. corpo inválido (campo faltando, e-mail malformado, cartão sem 16 dígitos)
       -> 422 invalid_request;
    2. evento inexistente, em rascunho ou cancelado -> 404 event_not_available;
    3. sem vaga -> 409 sold_out.

    A resposta sai SEM esperar o gateway (R06): o ingresso nasce pendente e a
    cobrança é pedida em seguida, como na vitrine.
    """
    raise NaoImplementado("F5: comprar")


@roteador.get("/tickets/{ticket_id}", dependencies=EXIGE_CHAVE)
def consultar_ingresso(request: Request, ticket_id: str):
    """GET /api/partner/tickets/{ticketId} -> 200, de QUALQUER canal de venda (R09).

    Resposta: `{"ticketId": ..., "code": ..., "eventId": ..., "status": ...,
    "checkedIn": false}`. Ingresso inexistente -> 404 `{"error":"ticket_not_found"}`.

    Levante `IngressoNaoEncontrado` (de `dominio.erros`): o tratador de erros do
    produto já transforma isso em `{"error":"ticket_not_found"}` com status 404.
    """
    raise NaoImplementado("F5: consultar_ingresso")
