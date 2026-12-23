"""F3 — Rota interna que recebe a resposta do gateway de pagamento."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ... import db
from . import webhook

roteador = APIRouter()


class RespostaDoGateway(BaseModel):
    referencia: str
    resultado: str


@roteador.post("/internos/pagamentos/callback")
def receber_resposta(request: Request, corpo: RespostaDoGateway):
    """Recebe a decisão do gateway e aplica ao ingresso (R08).

    É rota INTERNA do produto: o único chamador é o serviço `gateway`, pela rede do
    compose — não faz parte de nenhum contrato público e não tem autenticação por
    chave de parceiro.

    Resposta: 200 com `{"resultado": "<o que aconteceu>"}`. Resultado de referência
    desconhecida também é 200 (o gateway não deve ficar repetindo para sempre).
    """
    with db.conexao() as conn:
        aconteceu = webhook.aplicar_resultado(conn, referencia=corpo.referencia, resultado=corpo.resultado)
    return JSONResponse({"resultado": aconteceu})
