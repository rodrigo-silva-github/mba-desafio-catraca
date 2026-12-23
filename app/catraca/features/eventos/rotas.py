"""F1 — Rotas de eventos: vitrine, área do organizador e página de gestão (R04).

As URLs e o nome dos campos de formulário fazem parte da interface congelada: as
outras features (F2, F6, F7, F8) penduram comportamento nelas.
"""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ... import composicao, db, web
from ...dominio.erros import ErroDeValidacao
from ..compra import inventario
from ..contas import guardas
from . import servico

roteador = APIRouter()


def _pagina_de_erro(request: Request, nome: str, contexto: dict, mensagem: str):
    """Renderiza a tela de novo com a mensagem de R01 e o status 400.

    R01 exige recusa com mensagem, não um 400 sem corpo (spec, decisão 3): o
    organizador volta ao formulário vendo o motivo, e nada foi gravado.
    """
    resposta = web.pagina(request, nome, {**contexto, "erro": mensagem})
    resposta.status_code = 400
    return resposta


# ----------------------------------------------------------------- vitrine (R02)


@roteador.get("/", response_class=HTMLResponse)
def vitrine(request: Request):
    with db.conexao() as conn:
        eventos = servico.listar_eventos_publicos(conn)
        disponibilidade = {evento.id: inventario.vagas_disponiveis(conn, evento) for evento in eventos}
    return web.pagina(
        request,
        "vitrine.html",
        {"eventos": eventos, "disponibilidade": disponibilidade},
    )


# ------------------------------------------------------- área do organizador (R04)


@roteador.get("/organizador")
def area_do_organizador(request: Request):
    return RedirectResponse("/organizador/eventos", status_code=303)


@roteador.get("/organizador/eventos", response_class=HTMLResponse)
def lista_de_eventos(request: Request):
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        eventos = servico.listar_eventos_do_organizador(conn, organizador.id)
    return web.pagina(request, "organizador/eventos.html", {"eventos": eventos})


@roteador.get("/organizador/eventos/novo", response_class=HTMLResponse)
def formulario_de_novo_evento(request: Request):
    guardas.exigir_organizador(request)
    return web.pagina(request, "organizador/novo_evento.html", {"evento": None, "valores": {}})


@roteador.post("/organizador/eventos")
def criar(
    request: Request,
    nome: str = Form(""),
    inicio: str = Form(""),
    local: str = Form(""),
    lotacao: str = Form(""),
    preco: str = Form(""),
):
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        try:
            evento = servico.criar_evento(
                conn,
                organizador.id,
                nome=nome,
                inicio=web.ler_data_hora(inicio),
                local=local,
                lotacao=web.ler_inteiro(lotacao),
                preco_centavos=web.ler_centavos(preco),
            )
        except ErroDeValidacao as erro:
            return _pagina_de_erro(
                request,
                "organizador/novo_evento.html",
                {
                    "evento": None,
                    "valores": {
                        "nome": nome,
                        "inicio": inicio,
                        "local": local,
                        "lotacao": lotacao,
                        "preco": preco,
                    },
                },
                str(erro),
            )
    return RedirectResponse(f"/organizador/eventos/{evento.id}?recado=Evento+criado", status_code=303)


@roteador.get("/organizador/eventos/{evento_id}", response_class=HTMLResponse)
def gestao(request: Request, evento_id: str):
    """A página de gestão com URL própria (R04) — o endereço que o avaliador copia."""
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        evento = guardas.exigir_evento_do_organizador(conn, evento_id, organizador.id)
        painel = composicao.painel_do_evento(conn, evento)
    return web.pagina(
        request,
        "organizador/gestao.html",
        {
            "evento": evento,
            "painel": painel,
            "mensagem_de_checkin": request.query_params.get("checkin"),
        },
    )


@roteador.post("/organizador/eventos/{evento_id}/editar")
def editar(
    request: Request,
    evento_id: str,
    nome: str = Form(""),
    inicio: str = Form(""),
    local: str = Form(""),
    lotacao: str = Form(""),
    preco: str = Form(""),
):
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        evento = guardas.exigir_evento_do_organizador(conn, evento_id, organizador.id)
        try:
            servico.editar_evento(
                conn,
                evento_id,
                nome=nome,
                inicio=web.ler_data_hora(inicio),
                local=local,
                lotacao=web.ler_inteiro(lotacao),
                preco_centavos=web.ler_centavos(preco),
            )
        except ErroDeValidacao as erro:
            painel = composicao.painel_do_evento(conn, evento)
            return _pagina_de_erro(
                request,
                "organizador/gestao.html",
                {"evento": evento, "painel": painel, "mensagem_de_checkin": None},
                str(erro),
            )
    return RedirectResponse(f"/organizador/eventos/{evento_id}?recado=Evento+atualizado", status_code=303)


@roteador.post("/organizador/eventos/{evento_id}/publicar")
def publicar(request: Request, evento_id: str):
    organizador = guardas.exigir_organizador(request)
    with db.conexao() as conn:
        evento = guardas.exigir_evento_do_organizador(conn, evento_id, organizador.id)
        try:
            servico.publicar_evento(conn, evento_id)
        except ErroDeValidacao as erro:
            painel = composicao.painel_do_evento(conn, evento)
            return _pagina_de_erro(
                request,
                "organizador/gestao.html",
                {"evento": evento, "painel": painel, "mensagem_de_checkin": None},
                str(erro),
            )
    return RedirectResponse(f"/organizador/eventos/{evento_id}?recado=Evento+publicado", status_code=303)
