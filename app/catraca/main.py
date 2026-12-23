"""Ponto de composição: monta o produto a partir das features.

Nada de regra de negócio aqui. O que este arquivo faz:

1. aplica as migrações na subida;
2. carrega a seed quando `CATRACA_SEMEAR=1` (padrão do compose), para que o comando
   de subida deixe o produto pronto sem nenhum outro passo;
3. carrega o usuário da sessão em `request.state.usuario` (o gancho que as guardas
   de F2 usam);
4. inclui o roteador de cada feature;
5. traduz os erros do domínio para a resposta certa — JSON na API de parceiros,
   página nos demais caminhos.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import db, seed as seed_modulo, web
from .config import CONFIG
from .dominio.erros import AcessoNegado, ErroDoProduto, NaoAutenticado, NaoEncontrado, NaoImplementado
from .features import ROTEADORES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("catraca")

CAMINHOS_INTERNOS = ("/estatico", "/saude")


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    db.migrar()
    if CONFIG.semear_ao_subir:
        resumo = seed_modulo.semear()
        log.info("seed carregada: %s", resumo)
    yield


app = FastAPI(
    title="Catraca",
    lifespan=ciclo_de_vida,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.mount("/estatico", StaticFiles(directory=str(web.PASTA_DE_ESTATICOS)), name="estatico")


@app.middleware("http")
async def carregar_usuario_da_sessao(request: Request, call_next):
    request.state.usuario = None
    if not request.url.path.startswith(CAMINHOS_INTERNOS):
        from .features.contas import servico as contas

        try:
            request.state.usuario = contas.usuario_atual(request)
        except Exception:  # sessão ilegível não pode derrubar a página
            log.warning("não foi possível ler a sessão", exc_info=True)
    return await call_next(request)


@app.get("/saude")
def saude() -> dict:
    return {"status": "ok"}


# ------------------------------------------------------------------- erros


def _e_api(request: Request) -> bool:
    return request.url.path.startswith("/api/")


@app.exception_handler(ErroDoProduto)
async def tratar_erro_do_produto(request: Request, exc: ErroDoProduto):
    if _e_api(request):
        return JSONResponse({"error": exc.codigo}, status_code=exc.status_http)
    if isinstance(exc, NaoAutenticado):
        return RedirectResponse("/entrar?erro=Entre+para+continuar", status_code=303)
    if isinstance(exc, AcessoNegado):
        return web.pagina(
            request,
            "403.html",
            {"mensagem": str(exc) or "Acesso negado"},
            status_code=exc.status_http,
        )
    if isinstance(exc, NaoEncontrado):
        return web.pagina(
            request,
            "404.html",
            {"mensagem": str(exc) or "Não encontrado"},
            status_code=exc.status_http,
        )
    if isinstance(exc, NaoImplementado):
        return web.pagina(
            request,
            "erro.html",
            {"mensagem": f"Ainda não implementado: {exc}"},
            status_code=exc.status_http,
        )
    return web.pagina(
        request, "erro.html", {"mensagem": str(exc)}, status_code=exc.status_http
    )


@app.exception_handler(404)
async def tratar_404(request: Request, exc):
    if _e_api(request):
        return JSONResponse({"error": "not_found"}, status_code=404)
    return HTMLResponse(web.templates.get_template("404.html").render(
        request=request, usuario=getattr(request.state, "usuario", None), mensagem="Página não encontrada"
    ), status_code=404)


# ------------------------------------------------------------------ rotas

for _roteador in ROTEADORES:
    app.include_router(_roteador)
