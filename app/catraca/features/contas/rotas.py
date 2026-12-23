"""F2 — Rotas de conta: entrar, criar conta e sair."""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ... import db, web
from ...dominio.erros import ErroDeValidacao
from . import servico

roteador = APIRouter()


@roteador.get("/entrar", response_class=HTMLResponse)
def formulario_de_entrada(request: Request):
    return web.pagina(request, "entrar.html", {"email": ""})


@roteador.post("/entrar")
def entrar(
    request: Request,
    email: str = Form(""),
    senha: str = Form(""),
):
    with db.conexao() as conn:
        usuario = servico.autenticar(conn, email=email, senha=senha)
        if usuario is None:
            return web.pagina(
                request,
                "entrar.html",
                {"email": email, "erro": "E-mail ou senha incorretos"},
            )
        resposta = RedirectResponse("/meus-ingressos" if usuario.e_participante else "/organizador/eventos", status_code=303)
        servico.iniciar_sessao(conn, resposta, usuario)
    return resposta


@roteador.get("/criar-conta", response_class=HTMLResponse)
def formulario_de_conta(request: Request):
    return web.pagina(request, "criar_conta.html", {"nome": "", "email": ""})


@roteador.post("/criar-conta")
def criar_conta(
    request: Request,
    nome: str = Form(""),
    email: str = Form(""),
    senha: str = Form(""),
):
    try:
        with db.conexao() as conn:
            usuario = servico.criar_conta_participante(conn, nome=nome, email=email, senha=senha)
            resposta = RedirectResponse("/meus-ingressos?recado=Conta+criada", status_code=303)
            servico.iniciar_sessao(conn, resposta, usuario)
    except ErroDeValidacao as erro:
        # Re-renderiza o PRÓPRIO formulário com a mensagem, em vez de estourar um 400
        # seco: o cadastro recusado devolve o usuário ao ponto de partida (F2-C2).
        pagina = web.pagina(
            request,
            "criar_conta.html",
            {"nome": nome, "email": email, "erro": str(erro)},
        )
        pagina.status_code = 400
        return pagina
    return resposta


@roteador.post("/sair")
def sair(request: Request):
    with db.conexao() as conn:
        resposta = RedirectResponse("/?recado=Até+logo", status_code=303)
        servico.encerrar_sessao(conn, request, resposta)
    return resposta
