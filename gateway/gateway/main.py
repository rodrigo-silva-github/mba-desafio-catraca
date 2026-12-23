"""Gateway de pagamento simulado — o serviço, não a decisão.

Contrato deste serviço (não é contrato público do produto; é o combinado entre o
produto e o gateway simulado):

    POST /cobrancas
      corpo:  { "referencia": "cob_ab12cd", "valor_centavos": 10000,
                "final_cartao": "0001", "callback_url": "http://app:8000/..." }
      resposta: 202 { "referencia": ..., "resultado": "agendado", "atraso_ms": 3421 }

      Agenda a decisão e devolve na hora. Nada de esperar aqui: quem espera é uma
      tarefa em segundo plano que, quando o atraso passa, faz

        POST <callback_url>  { "referencia": ..., "resultado": "approved"|"declined" }

    GET /cobrancas          lista das cobranças recebidas (inspeção e evidência)
    GET /saude              200

O gateway repete o callback algumas vezes se o produto não estiver no ar (o produto
pode estar reiniciando); a idempotência do lado do produto é que garante que repetir
não estorne ingresso.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import regras

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("gateway")

# Quantas vezes tentar entregar o callback, e a espera crescente entre tentativas.
TENTATIVAS_DE_CALLBACK = 3
ESPERA_INICIAL = 0.5
TIMEOUT_DO_CALLBACK = 5.0

app = FastAPI(title="Gateway de pagamento simulado", docs_url=None, redoc_url=None, openapi_url=None)


class CobrancaRecebida(BaseModel):
    referencia: str
    final_cartao: str
    valor_centavos: int = 0
    callback_url: str


@dataclass
class Cobranca:
    referencia: str
    final_cartao: str
    valor_centavos: int
    callback_url: str
    resultado: str
    atraso_ms: int
    atraso_s: float
    criada_em: datetime
    entregue: bool = False
    entregue_em: datetime | None = None
    tentativas: int = 0


# O gateway simulado não tem banco: guarda as cobranças em memória, sob um lock.
_cobrancas: list[Cobranca] = []
_lock = threading.Lock()


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _como_json(cobranca: Cobranca) -> dict:
    return {
        "referencia": cobranca.referencia,
        "final_cartao": cobranca.final_cartao,
        "valor_centavos": cobranca.valor_centavos,
        "resultado": cobranca.resultado,
        "atraso_ms": cobranca.atraso_ms,
        "entregue": cobranca.entregue,
        "tentativas": cobranca.tentativas,
        "recebida_em": cobranca.criada_em.isoformat(),
        "entregue_em": cobranca.entregue_em.isoformat() if cobranca.entregue_em else None,
    }


async def _entregar_callback(cobranca: Cobranca) -> bool:
    """Faz o POST ao produto, com algumas tentativas de espera crescente."""
    espera = ESPERA_INICIAL
    for tentativa in range(1, TENTATIVAS_DE_CALLBACK + 1):
        cobranca.tentativas = tentativa
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_DO_CALLBACK) as cliente:
                resposta = await cliente.post(
                    cobranca.callback_url,
                    json={"referencia": cobranca.referencia, "resultado": cobranca.resultado},
                )
            if resposta.status_code < 500:
                return True
            log.warning(
                "callback de %s devolveu HTTP %s (tentativa %s)",
                cobranca.referencia,
                resposta.status_code,
                tentativa,
            )
        except Exception:
            log.warning(
                "falha ao entregar o callback de %s (tentativa %s)",
                cobranca.referencia,
                tentativa,
                exc_info=True,
            )
        if tentativa < TENTATIVAS_DE_CALLBACK:
            await asyncio.sleep(espera)
            espera *= 2
    return False


async def _decidir_depois(cobranca: Cobranca) -> None:
    """Dorme o atraso efetivo e então entrega o veredito ao produto."""
    await asyncio.sleep(cobranca.atraso_s)
    entregue = await _entregar_callback(cobranca)
    with _lock:
        cobranca.entregue = entregue
        if entregue:
            cobranca.entregue_em = _agora()


@app.get("/saude")
def saude() -> dict:
    return {"status": "ok", "modo": regras.velocidade()}


@app.post("/cobrancas", status_code=202)
async def receber_cobranca(corpo: CobrancaRecebida) -> JSONResponse:
    """Aceita a cobrança e agenda a resposta para daqui a pouco.

    Responde 202 IMEDIATAMENTE, sem esperar nada: a decisão pelo final do cartão já
    é conhecida e vai no corpo; o callback sai quando o atraso (efetivo) passar.
    """
    resultado, atraso_sorteado = regras.decidir(corpo.final_cartao)
    atraso_efetivo = regras.atraso_efetivo(atraso_sorteado)
    atraso_ms = int(round(atraso_efetivo * 1000))

    cobranca = Cobranca(
        referencia=corpo.referencia,
        final_cartao=corpo.final_cartao,
        valor_centavos=corpo.valor_centavos,
        callback_url=corpo.callback_url,
        resultado=resultado,
        atraso_ms=atraso_ms,
        atraso_s=atraso_efetivo,
        criada_em=_agora(),
    )
    with _lock:
        _cobrancas.append(cobranca)

    log.info(
        "cobrança %s agendada: %s em %sms",
        cobranca.referencia,
        resultado,
        atraso_ms,
    )
    asyncio.create_task(_decidir_depois(cobranca))

    return JSONResponse(
        {"referencia": cobranca.referencia, "resultado": "agendado", "atraso_ms": atraso_ms},
        status_code=202,
    )


@app.get("/cobrancas")
def listar_cobrancas() -> JSONResponse:
    """As cobranças recebidas, da mais recente para a mais antiga."""
    with _lock:
        recentes = list(reversed(_cobrancas))
    return JSONResponse([_como_json(cobranca) for cobranca in recentes])
