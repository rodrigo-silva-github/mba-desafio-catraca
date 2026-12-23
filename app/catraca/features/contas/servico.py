"""F2 — Contas e sessão: cadastro de participante, entrada, saída e sessão.

INTERFACES CONGELADAS NO ALICERCE (docs/prd.md, seção 9).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Request
from psycopg.errors import UniqueViolation

from ... import db
from ...config import CONFIG
from ...dominio import identificadores, senhas
from ...dominio.erros import ErroDeValidacao
from ...dominio.estados import PAPEL_PARTICIPANTE
from ...dominio.modelos import Usuario

NOME_DO_COOKIE = None  # usa CONFIG.cookie_sessao; aqui só para documentar

SEGUNDOS_POR_DIA = 24 * 60 * 60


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

    **Regra compartilhada:** F5 (API de parceiros) importa esta função para validar
    `buyerEmail` no contrato fixo; o cadastro de participante a usa aqui mesmo. Se a
    regra mudar, muda num lugar só — e as duas bordas continuam de acordo.
    """
    if not email:
        return False
    if any(caractere.isspace() for caractere in email):
        return False
    if email.count("@") != 1:
        return False
    local, _, dominio = email.partition("@")
    if not local:
        return False
    if "." not in dominio:
        return False
    # Cada rótulo do domínio tem de ser não vazio (recusa "a@.com", "a@b.", "a@b..c").
    if any(not rotulo for rotulo in dominio.split(".")):
        return False
    return True


def criar_conta_participante(conn, *, nome: str | None, email: str | None, senha: str | None) -> Usuario:
    """Cria uma conta de PARTICIPANTE (o organizador não se cadastra pelo produto).

    Recusa nome/e-mail/senha vazios, e-mail malformado e e-mail já cadastrado
    (comparação por `lower(email)`), levantando `ErroDeValidacao` com mensagem em
    português. A senha nunca é guardada em claro: use
    `catraca.dominio.senhas.gerar_hash`.

    O papel é SEMPRE `participante` — não existe cadastro de organizador, e nenhum
    papel vindo do formulário é levado em conta (F2-C5).
    """
    nome = (nome or "").strip()
    email = (email or "").strip()

    if not nome:
        raise ErroDeValidacao("Informe o seu nome.")
    if email == "" or not email_valido(email):
        raise ErroDeValidacao("Informe um e-mail válido.")
    if senha is None or not senha.strip():
        raise ErroDeValidacao("Informe uma senha.")

    ja_existe = conn.execute(
        "select 1 from usuarios where lower(email) = lower(%s)",
        (email,),
    ).fetchone()
    if ja_existe:
        raise ErroDeValidacao("Este e-mail já está cadastrado.")

    usuario_id = "usr_" + identificadores.novo_codigo().lower()
    try:
        conn.execute(
            """
            insert into usuarios (id, nome, email, senha_hash, papel)
            values (%s, %s, %s, %s, %s)
            """,
            (usuario_id, nome, email, senhas.gerar_hash(senha), PAPEL_PARTICIPANTE),
        )
    except UniqueViolation:
        # Corrida entre duas requisições com o mesmo e-mail: a restrição única do
        # banco é quem decide, e a resposta é a mesma do caminho normal.
        raise ErroDeValidacao("Este e-mail já está cadastrado.") from None

    linha = conn.execute("select * from usuarios where id = %s", (usuario_id,)).fetchone()
    return linha_para_usuario(linha)


def autenticar(conn, *, email: str | None, senha: str | None) -> Usuario | None:
    """Devolve o usuário quando e-mail e senha batem; None em qualquer outro caso.

    Sem mensagem diferente para "e-mail não existe" e "senha errada" — quem chama só
    sabe que não autenticou.
    """
    if not email or not senha:
        return None
    linha = conn.execute(
        "select * from usuarios where lower(email) = lower(%s)",
        (email.strip(),),
    ).fetchone()
    if linha is None:
        return None
    if not senhas.conferir(senha, linha["senha_hash"]):
        return None
    return linha_para_usuario(linha)


def usuario_atual(request: Request) -> Usuario | None:
    """Lê o cookie de sessão da requisição e devolve o usuário, ou None.

    Chamado pelo middleware de `main.py` em TODA requisição: não pode levantar
    exceção por cookie ausente, malformado, expirado ou apontando para usuário
    apagado. Sessões vivem na tabela `sessoes`.
    """
    try:
        token = request.cookies.get(CONFIG.cookie_sessao)
        if not token:
            return None
        with db.conexao() as conn:
            linha = conn.execute(
                """
                select u.id, u.nome, u.email, u.papel, u.criado_em
                  from sessoes s
                  join usuarios u on u.id = s.usuario_id
                 where s.token = %s
                   and s.expira_em > now()
                """,
                (token,),
            ).fetchone()
        if linha is None:
            return None
        return linha_para_usuario(linha)
    except Exception:
        # Sessão ilegível (cookie estranho, banco fora) nunca derruba a página: a
        # requisição segue como visitante.
        return None


def iniciar_sessao(conn, resposta, usuario: Usuario) -> str:
    """Grava uma sessão nova (token, usuário, expira em N dias) e escreve o cookie
    HttpOnly em `resposta`. O cookie vem de `CONFIG.cookie_sessao`."""
    token = identificadores.novo_token_de_sessao()
    conn.execute(
        "insert into sessoes (token, usuario_id, expira_em) values (%s, %s, %s)",
        (token, usuario.id, expiracao_daqui_a()),
    )
    resposta.set_cookie(
        key=CONFIG.cookie_sessao,
        value=token,
        max_age=CONFIG.dias_de_sessao * SEGUNDOS_POR_DIA,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return token


def encerrar_sessao(conn, request: Request, resposta) -> None:
    """Apaga a linha da sessão e limpa o cookie. Não falha se já não existia."""
    token = request.cookies.get(CONFIG.cookie_sessao)
    if token:
        conn.execute("delete from sessoes where token = %s", (token,))
    resposta.delete_cookie(CONFIG.cookie_sessao, path="/")


def expiracao_daqui_a(dias: int | None = None) -> datetime:
    """Instante de expiração da sessão, sempre aware e em UTC."""
    quando = CONFIG.dias_de_sessao if dias is None else dias
    return datetime.now(timezone.utc) + timedelta(days=quando)
