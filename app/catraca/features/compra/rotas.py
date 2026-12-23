"""F4 — Rotas da compra na vitrine e de "Meus ingressos"."""

from __future__ import annotations

from urllib.parse import quote_plus

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ... import db, web
from ...dominio.erros import NaoEncontrado
from ...dominio.estados import CANAL_WEB, MENSAGEM_ESGOTADO
from ..contas import guardas
from ..eventos import servico as eventos
from ..pagamentos import cliente as pagamentos
from . import inventario

roteador = APIRouter()

MENSAGEM_CARTAO_INVALIDO = "Cartão inválido: informe os 16 dígitos."
RECADO_COMPRA_REGISTRADA = "Compra registrada. O pagamento está sendo processado."


def _vitrine_com(request: Request, mensagem: str, status_code: int):
    """A vitrine re-renderizada com a mensagem, no status do erro (R07, F3-C8).

    É o mesmo conteúdo da vitrine (F1), mas a resposta é o status certo: `409` para
    esgotado, `400` para cartão fora de 16 dígitos. Nada foi gravado quando chegamos
    aqui — a recusa acontece antes de qualquer INSERT.
    """
    with db.conexao() as conn:
        publicados = eventos.listar_eventos_publicos(conn)
        disponibilidade = {
            evento.id: inventario.vagas_disponiveis(conn, evento) for evento in publicados
        }
    return web.pagina(
        request,
        "vitrine.html",
        {"eventos": publicados, "disponibilidade": disponibilidade, "erro": mensagem},
        status_code=status_code,
    )


@roteador.post("/eventos/{evento_id}/compras")
def comprar(request: Request, evento_id: str, cartao: str = Form("")):
    """Compra de UM ingresso pelo participante logado (R06).

    Passos, na ordem:

    1. `guardas.exigir_participante(request)` — sem sessão de participante, ninguém
       compra; visitante vai para o login e organizador leva recusa, ANTES de
       qualquer trabalho;
    2. valida o FORMATO do cartão (exatamente 16 dígitos) ANTES de criar ingresso —
       fora disso, volta para a vitrine com a mensagem de erro e nada é gravado;
    3. `inventario.abrir_compra(..., canal=CANAL_WEB, comprador_usuario_id=...)` e
       trata os erros: `sold_out` -> a vitrine exibe "Ingressos esgotados";
       `event_not_available` -> 404;
    4. dando certo, pede a cobrança ao gateway (F3) e redireciona para
       `/meus-ingressos` — SEM esperar a resposta do gateway (R06).
    """
    participante = guardas.exigir_participante(request)

    final = pagamentos.validar_cartao(cartao)
    if final is None:
        return _vitrine_com(request, MENSAGEM_CARTAO_INVALIDO, 400)

    with db.conexao() as conn:
        evento = eventos.carregar_evento(conn, evento_id)
        resultado = inventario.abrir_compra(
            conn,
            evento_id=evento_id,
            canal=CANAL_WEB,
            comprador_email=participante.email,
            comprador_usuario_id=participante.id,
            final_cartao=final[-4:],
        )

    if resultado.erro == inventario.ERRO_EVENTO_INDISPONIVEL:
        raise NaoEncontrado("Evento não disponível para compra.")
    if resultado.erro == inventario.ERRO_ESGOTADO:
        return _vitrine_com(request, MENSAGEM_ESGOTADO, 409)

    ingresso = resultado.ingresso
    if ingresso is None or evento is None:  # defesa: nunca chega aqui sem ingresso
        raise NaoEncontrado("Evento não disponível para compra.")

    # A transação JÁ FECHOU (o `with conexao()` de cima commitou e soltou a trava).
    # A cobrança sai aqui, fora dela e sem bloquear a resposta ao comprador (ADR 0003).
    pagamentos.solicitar_cobranca(ingresso, evento)

    return RedirectResponse(
        "/meus-ingressos?recado=" + quote_plus(RECADO_COMPRA_REGISTRADA),
        status_code=303,
    )


@roteador.get("/meus-ingressos", response_class=HTMLResponse)
def meus_ingressos(request: Request):
    """"Meus ingressos" do participante logado: evento, status e código (R09).

    Só os ingressos comprados POR ELE (`comprador_usuario_id`), com o evento junto
    para exibir nome e data. O código que aparece aqui é o mesmo que o check-in
    (F6) aceita.
    """
    participante = guardas.exigir_participante(request)
    with db.conexao() as conn:
        ingressos = inventario.listar_ingressos_do_comprador(conn, participante.id)
    return web.pagina(request, "meus_ingressos.html", {"ingressos": ingressos})
