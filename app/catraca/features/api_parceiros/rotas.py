"""F5 — API de parceiros: contrato FIXO, conferido por curl pelo avaliador.

Nada aqui é decisão de design: os campos, os status HTTP e os códigos de erro são do
brief. A ordem de validação também é:

    X-Api-Key  ->  401 {"error":"unauthorized"}
    corpo      ->  422 {"error":"invalid_request"}
    evento     ->  404 {"error":"event_not_available"}
    vaga       ->  409 {"error":"sold_out"}

O corpo de erro é sempre `{"error": "<codigo>"}`, com essas strings exatas.

A ordem é garantida pelo desenho: a chave é uma dependência de rota (roda antes de
tudo); o corpo é lido e validado à mão no início do handler (antes de qualquer query);
só então o evento é resolvido (404); e só então a vaga é disputada (409). O corpo é
validado à mão — e não por um parâmetro de corpo do FastAPI — porque o tratador do
produto só conhece `ErroDoProduto`: levantando `CorpoInvalido` nós mantemos o envelope
`{"error":"invalid_request"}`, que é o que o contrato fixo exige.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, Request
from pydantic import ValidationError

from ... import db
from ...config import CONFIG
from ...dominio.erros import (
    ChaveInvalida,
    CorpoInvalido,
    EventoIndisponivel,
    IngressoNaoEncontrado,
    SemVaga,
)
from ...dominio.estados import CANAL_PARCEIRO
from ..compra import inventario
from ..contas import servico as contas
from ..eventos import servico as eventos
from ..pagamentos import cliente as pagamentos
from .esquemas import CompraRequest

roteador = APIRouter(prefix="/api/partner", tags=["parceiros"])

# Os corpos de erro do contrato, em um lugar só, para não serem digitados duas vezes.
RESPOSTA_NAO_AUTORIZADO = {"error": "unauthorized"}
RESPOSTA_ERRO_DE_CORPO = {"error": "invalid_request"}
RESPOSTA_EVENTO_INDISPONIVEL = {"error": "event_not_available"}
RESPOSTA_ESGOTADO = {"error": "sold_out"}
RESPOSTA_INGRESSO_NAO_ENCONTRADO = {"error": "ticket_not_found"}


# ------------------------------------------------------------------ fuso do produto


def _fuso_do_produto() -> ZoneInfo:
    """O fuso do produto (`CONFIG.fuso`); UTC se a base de fusos faltar na imagem."""
    try:
        return ZoneInfo(CONFIG.fuso)
    except Exception:  # base de fusos ausente não pode derrubar a listagem
        return ZoneInfo("UTC")


FUSO_DO_PRODUTO = _fuso_do_produto()


def _starts_at(inicio: datetime | None) -> str | None:
    """O instante (guardado em UTC) no fuso do produto, ISO-8601 com offset explícito.

    Ex.: `2026-12-05T21:00:00-03:00`. `datetime.isoformat()` de um instante aware já
    traz o offset; o que importa é converter para o fuso do produto ANTES.
    """
    if inicio is None:
        return None
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=timezone.utc)
    return inicio.astimezone(FUSO_DO_PRODUTO).isoformat()


# ------------------------------------------------------------------------ chave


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


# ---------------------------------------------------------------------- validação


def _corpo_da_compra(dados: object) -> tuple[str, str]:
    """Valida o corpo de `.../purchases` e devolve `(buyerEmail, cardNumber)`.

    Cobre os três casos de `invalid_request` do brief, todos como `CorpoInvalido` (422):
    campo faltando, e-mail malformado e cartão fora de 16 dígitos. As regras de e-mail e
    de cartão são as COMPARTILHADAS (F2 e F3), não uma cópia local. Roda antes de
    resolver o evento, para que corpo inválido responda 422 e não 404.
    """
    if not isinstance(dados, dict):
        raise CorpoInvalido("O corpo da compra precisa ser um objeto JSON.")
    try:
        pedido = CompraRequest.model_validate(dados)
    except ValidationError:
        raise CorpoInvalido("Campos do corpo ausentes ou de tipo inválido.") from None

    if not contas.email_valido(pedido.buyerEmail):
        raise CorpoInvalido("E-mail do comprador malformado.")
    if pagamentos.validar_cartao(pedido.cardNumber) is None:
        raise CorpoInvalido("Cartão fora do formato de 16 dígitos.")
    return pedido.buyerEmail, pedido.cardNumber


# -------------------------------------------------------------------------- rotas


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
    with db.conexao() as conn:
        publicos = eventos.listar_eventos_publicos(conn)
        return [
            {
                "id": evento.id,
                "name": evento.nome,
                "startsAt": _starts_at(evento.inicio),
                "priceCents": evento.preco_centavos,
                "availableSeats": inventario.vagas_disponiveis(conn, evento),
            }
            for evento in publicos
        ]


@roteador.post("/events/{evento_id}/purchases", dependencies=EXIGE_CHAVE, status_code=202)
async def comprar(request: Request, evento_id: str):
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
    # O corpo é lido à mão: é o que mantém o envelope `{"error":"invalid_request"}`.
    try:
        dados = await request.json()
    except Exception:
        raise CorpoInvalido("O corpo da compra precisa ser um JSON válido.") from None
    buyer_email, card_number = _corpo_da_compra(dados)

    with db.conexao() as conn:
        evento = eventos.carregar_evento(conn, evento_id)
        if evento is None or not evento.esta_a_venda:
            # Inexistente, rascunho ou cancelado: o MESMO 404, sem vazar o estado (R02).
            raise EventoIndisponivel("Evento indisponível para compra.")

        resultado = inventario.abrir_compra(
            conn,
            evento_id=evento_id,
            canal=CANAL_PARCEIRO,
            comprador_email=buyer_email,
            comprador_usuario_id=None,
            # Só o FINAL do cartão é guardado e enviado ao gateway — é por ele que o
            # gateway decide —, como na vitrine. O formato de 16 dígitos já foi validado.
            final_cartao=card_number[-4:],
        )
        if resultado.erro == inventario.ERRO_EVENTO_INDISPONIVEL:
            raise EventoIndisponivel("Evento indisponível para compra.")
        if resultado.erro == inventario.ERRO_ESGOTADO:
            raise SemVaga("Sem vaga disponível para este evento.")
        ingresso = resultado.ingresso
        if ingresso is None:  # defensivo: `abrir_compra` devolve ingresso XOR erro
            raise EventoIndisponivel("Evento indisponível para compra.")

    # A cobrança acontece DEPOIS do commit e fora da transação (ADR 0003): a resposta
    # sai primeiro, o gateway decide por callback.
    pagamentos.solicitar_cobranca(ingresso, evento)
    return {"ticketId": ingresso.id, "code": ingresso.codigo, "status": ingresso.status}


@roteador.get("/tickets/{ticket_id}", dependencies=EXIGE_CHAVE)
def consultar_ingresso(request: Request, ticket_id: str):
    """GET /api/partner/tickets/{ticketId} -> 200, de QUALQUER canal de venda (R09).

    Resposta: `{"ticketId": ..., "code": ..., "eventId": ..., "status": ...,
    "checkedIn": false}`. Ingresso inexistente -> 404 `{"error":"ticket_not_found"}`.

    Não filtra por dono: um ingresso comprado pela vitrine é consultável aqui igual ao
    comprado pela API (é o que prova a promessa de R09). `checkedIn` vem de `check_in_em`.
    """
    with db.conexao() as conn:
        ingresso = inventario.carregar_ingresso(conn, ticket_id)
    if ingresso is None:
        raise IngressoNaoEncontrado("Ingresso não encontrado.")
    return {
        "ticketId": ingresso.id,
        "code": ingresso.codigo,
        "eventId": ingresso.evento_id,
        "status": ingresso.status,
        "checkedIn": ingresso.check_in_em is not None,
    }
