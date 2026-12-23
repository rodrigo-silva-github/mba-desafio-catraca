"""F4 — Rotas da compra na vitrine e de "Meus ingressos"."""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ...dominio.erros import NaoImplementado

roteador = APIRouter()


@roteador.post("/eventos/{evento_id}/compras")
def comprar(request: Request, evento_id: str, cartao: str = Form("")):
    """Compra de UM ingresso pelo participante logado (R06).

    Passos, na ordem:

    1. `guardas.exigir_participante(request)` — sem sessão de participante, ninguém
       compra;
    2. valida o FORMATO do cartão (exatamente 16 dígitos) ANTES de criar ingresso —
       fora disso, volta para a vitrine com a mensagem de erro e nada é gravado;
    3. `inventario.abrir_compra(..., canal=CANAL_WEB, comprador_usuario_id=...)` e
       trata os erros: `sold_out` -> a vitrine exibe "Ingressos esgotados";
       `event_not_available` -> 404;
    4. dando certo, pede a cobrança ao gateway (F3) e redireciona para
       `/meus-ingressos` — SEM esperar a resposta do gateway (R06).
    """
    raise NaoImplementado("F4: comprar")


@roteador.get("/meus-ingressos", response_class=HTMLResponse)
def meus_ingressos(request: Request):
    """"Meus ingressos" do participante logado: evento, status e código (R09).

    Só os ingressos comprados POR ELE (`comprador_usuario_id`), com o evento junto
    para exibir nome e data. O código que aparece aqui é o mesmo que o check-in
    (F6) aceita.
    """
    raise NaoImplementado("F4: meus_ingressos")
