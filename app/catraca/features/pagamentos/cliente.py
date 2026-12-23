"""F3 — O lado do produto que conversa com o gateway de pagamento simulado.

O gateway é um serviço externo (serviço `gateway` do compose). O produto nunca decide
o resultado de um pagamento: ele pede a cobrança e espera o callback.
"""

from __future__ import annotations

import logging
import threading

import httpx

from ...config import CONFIG
from ...dominio.modelos import Evento, Ingresso

log = logging.getLogger("catraca.pagamentos")

# Rota interna do produto que recebe a resposta do gateway.
CAMINHO_DO_CALLBACK = "/internos/pagamentos/callback"

# Timeout curto: a resposta ao comprador não pode ficar presa ao gateway.
TIMEOUT_DA_SOLICITACAO = 3.0

# Quantos dígitos o número do cartão precisa ter (regra do produto, não do gateway).
DIGITOS_DO_CARTAO = 16


def validar_cartao(numero: str | None) -> str | None:
    """Só aceita 16 dígitos; devolve os 16 dígitos ou None se o formato é inválido.

    Fora disso a compra é rejeitada ANTES de criar o ingresso — a validação de
    formato não é do gateway, é do produto.
    """
    if numero is None:
        return None
    if numero.isdigit() and len(numero) == DIGITOS_DO_CARTAO:
        return numero
    return None


def _corpo_da_cobranca(ingresso: Ingresso) -> dict:
    return {
        "referencia": ingresso.referencia_pagamento,
        "valor_centavos": ingresso.preco_centavos,
        "final_cartao": ingresso.final_cartao,
        "callback_url": CONFIG.url_publica.rstrip("/") + CAMINHO_DO_CALLBACK,
    }


def _enviar(corpo: dict) -> None:
    """Faz o POST ao gateway em segundo plano. Nunca levanta: só registra."""
    destino = CONFIG.gateway_url.rstrip("/") + "/cobrancas"
    try:
        with httpx.Client(timeout=TIMEOUT_DA_SOLICITACAO) as cliente:
            resposta = cliente.post(destino, json=corpo)
        if resposta.status_code >= 400:
            log.warning(
                "gateway recusou a cobrança %s: HTTP %s",
                corpo.get("referencia"),
                resposta.status_code,
            )
    except Exception:  # gateway fora do ar não pode derrubar a compra (R06)
        log.warning(
            "não foi possível acionar o gateway para a cobrança %s",
            corpo.get("referencia"),
            exc_info=True,
        )


def solicitar_cobranca(ingresso: Ingresso, evento: Evento) -> None:
    """Pede a cobrança ao gateway SIMULADO, sem bloquear a resposta ao comprador (R06).

    Manda `referencia`, `valor_centavos`, `final_cartao` e a URL de callback para
    `{CONFIG.url_publica}{CAMINHO_DO_CALLBACK}`.

    A chamada NÃO pode atrasar a resposta HTTP da compra: o gateway responde na hora
    que agendou, e a decisão chega depois, por callback. Se o gateway estiver fora,
    a compra continua pendente e o produto não quebra — registre e siga.

    Necessidade de ser assíncrono (ADR 0003): um `POST` síncrono aqui prenderia a
    requisição de compra pelo tempo do gateway. Por isso o envio roda numa thread de
    fundo e a função devolve na hora, como o contrato pede (`-> None`).
    """
    corpo = _corpo_da_cobranca(ingresso)
    threading.Thread(target=_enviar, args=(corpo,), daemon=True).start()
