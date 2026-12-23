"""F2 — Contas e sessão: cadastro de participante, entrada, saída e sessão.

INTERFACES CONGELADAS NO ALICERCE (docs/prd.md, seção 9).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import Request

from ...dominio.erros import NaoImplementado
from ...dominio.modelos import Usuario

NOME_DO_COOKIE = None  # usa CONFIG.cookie_sessao; aqui só para documentar


def linha_para_usuario(linha: dict[str, Any]) -> Usuario:
    return Usuario(
        id=linha["id"],
        nome=linha["nome"],
        email=linha["email"],
        papel=linha["papel"],
        criado_em=linha.get("criado_em"),
    )


def email_valido(email: str | None) -> bool:
    """Validação mínima e honesta: um @, domínio com ponto, sem espaços.

    É a mesma regra que a API de parceiros usa em `buyerEmail` — uma conta de
    participante e um comprador de parceiro não podem discordar sobre o que é um
    e-mail bem formado.
    """
    raise NaoImplementado("F2: email_valido")


def criar_conta_participante(conn, *, nome: str | None, email: str | None, senha: str | None) -> Usuario:
    """Cria uma conta de PARTICIPANTE (o organizador não se cadastra pelo produto).

    Recusa nome/e-mail/senha vazios, e-mail malformado e e-mail já cadastrado
    (comparação por `lower(email)`), levantando `ErroDeValidacao` com mensagem em
    português. A senha nunca é guardada em claro: use
    `catraca.dominio.senhas.gerar_hash`.
    """
    raise NaoImplementado("F2: criar_conta_participante")


def autenticar(conn, *, email: str | None, senha: str | None) -> Usuario | None:
    """Devolve o usuário quando e-mail e senha batem; None em qualquer outro caso.

    Sem mensagem diferente para "e-mail não existe" e "senha errada".
    """
    raise NaoImplementado("F2: autenticar")


def usuario_atual(request: Request) -> Usuario | None:
    """Lê o cookie de sessão da requisição e devolve o usuário, ou None.

    Chamado pelo middleware de `main.py` em TODA requisição: não pode levantar
    exceção por cookie ausente, malformado, expirado ou apontando para usuário
    apagado. Sessões vivem na tabela `sessoes`.
    """
    raise NaoImplementado("F2: usuario_atual")


def iniciar_sessao(conn, resposta, usuario: Usuario) -> str:
    """Grava uma sessão nova (token, usuário, expira em N dias) e escreve o cookie
    HttpOnly em `resposta`. O cookie vem de `CONFIG.cookie_sessao`."""
    raise NaoImplementado("F2: iniciar_sessao")


def encerrar_sessao(conn, request: Request, resposta) -> None:
    """Apaga a linha da sessão e limpa o cookie."""
    raise NaoImplementado("F2: encerrar_sessao")


def expiracao_daqui_a(dias: int | None = None) -> datetime:
    raise NaoImplementado("F2: expiracao_daqui_a")
