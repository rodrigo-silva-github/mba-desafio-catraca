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

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="Gateway de pagamento simulado", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/saude")
def saude() -> dict:
    return {"status": "ok"}


@app.post("/cobrancas")
async def receber_cobranca(request: Request):
    """Aceita a cobrança e agenda a resposta para daqui a pouco."""
    raise NotImplementedError("F3/gateway: receber_cobranca")


@app.get("/cobrancas")
def listar_cobrancas() -> JSONResponse:
    """As cobranças recebidas, da mais recente para a mais antiga."""
    raise NotImplementedError("F3/gateway: listar_cobrancas")
