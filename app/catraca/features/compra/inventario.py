"""F4 — O inventário de vagas e a abertura de compra.

Duas coisas convivem aqui, de propósito:

**As derivações puras** (`vagas_ocupadas`, `vagas_disponiveis`) vieram prontas do
alicerce, junto com o esquema. Elas são leitura do modelo canônico (PRD, seção 3) e
três features diferentes precisam concordar sobre o mesmo número: a vitrine (F1), a
API de parceiros (F5) e o painel (F8). Deixar cada uma contar do seu jeito é
exatamente como a primeira tentativa do produto errou.

**`abrir_compra` é o coração de R07** e é o que F4 implementa: alocar vaga e criar o
ingresso pendente na MESMA transação que trava a linha do evento. Ver ADR 0002.
"""

from __future__ import annotations

from typing import Any

from psycopg.errors import UniqueViolation

from ...dominio import identificadores
from ...dominio.estados import EVENTO_CANCELADO, INGRESSO_PENDENTE, STATUS_QUE_OCUPAM_VAGA
from ...dominio.modelos import Evento, Ingresso, LinhaDeIngresso, ResultadoDaCompra

# Erros possíveis devolvidos em `ResultadoDaCompra.erro`. São os códigos que a API
# de parceiros publica e que a vitrine usa para escolher a tela.
ERRO_ESGOTADO = "sold_out"
ERRO_EVENTO_INDISPONIVEL = "event_not_available"

# Quantas vezes sortear o código antes de desistir. Uma colisão de 8 caracteres é
# improvável, não impossível: o retry a torna irrelevante (R09).
MAX_TENTATIVAS_DE_CODIGO = 8

# O ingresso nasce com tudo o que a compra sabe: canal, comprador, preço CONGELADO
# (R03) e a referência que o callback do gateway vai procurar (F3).
_SQL_INSERIR = """
    insert into ingressos
           (id, codigo, evento_id, status, canal,
            comprador_usuario_id, comprador_email, preco_centavos,
            final_cartao, referencia_pagamento)
    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    returning *
"""


def vagas_ocupadas(conn, evento_id: str) -> int:
    """Ingressos pendentes MAIS confirmados (R05).

    Nunca é uma coluna contadora: é contagem, feita dentro da mesma transação que
    decide a compra. Um contador guardado em coluna é o que permite oversell.
    """
    linha = conn.execute(
        """
        select count(*) as total
          from ingressos
         where evento_id = %s
           and status = any(%s)
        """,
        (evento_id, list(STATUS_QUE_OCUPAM_VAGA)),
    ).fetchone()
    return int(linha["total"])


def vagas_disponiveis(conn, evento: Evento) -> int:
    """Lotação menos vagas ocupadas; ZERO em evento cancelado (R05)."""
    if evento.status == EVENTO_CANCELADO:
        return 0
    return max(0, evento.lotacao - vagas_ocupadas(conn, evento.id))


def definir_referencia_da_cobranca() -> str:
    """Referência única da cobrança, usada entre o produto e o gateway.

    Vive aqui porque nasce junto com o ingresso.
    """
    return f"cob_{identificadores.novo_codigo().lower()}"


# ----------------------------------------------------------------- leituras de apoio
# `vagas_ocupadas` e `vagas_disponiveis` são a única fonte do número de vagas.
# Abaixo, o resto do que F5 (API) e F8 (painel) precisam e não deve ser reescrito
# por cada feature: a conversão de linha para o dataclass e as listagens de ingresso.


def linha_para_ingresso(linha: dict[str, Any]) -> Ingresso:
    """Converte uma linha de `ingressos` no dataclass Ingresso. Usado por toda a casa."""
    return Ingresso(
        id=linha["id"],
        codigo=linha["codigo"],
        evento_id=linha["evento_id"],
        status=linha["status"],
        canal=linha["canal"],
        preco_centavos=linha["preco_centavos"],
        comprador_email=linha.get("comprador_email"),
        comprador_usuario_id=linha.get("comprador_usuario_id"),
        final_cartao=linha.get("final_cartao"),
        referencia_pagamento=linha.get("referencia_pagamento"),
        check_in_em=linha.get("check_in_em"),
        resposta_do_gateway_em=linha.get("resposta_do_gateway_em"),
        criado_em=linha.get("criado_em"),
    )


def carregar_ingresso(conn, ingresso_id: str) -> Ingresso | None:
    """O ingresso pelo id, ou None. É o que `GET /api/partner/tickets/{id}` (F5) lê."""
    linha = conn.execute("select * from ingressos where id = %s", (ingresso_id,)).fetchone()
    return linha_para_ingresso(linha) if linha else None


def listar_ingressos_do_comprador(conn, usuario_id: str) -> list[LinhaDeIngresso]:
    """Os ingressos COMPRADOS por este usuário, com o evento de cada um (R09).

    Filtra por `comprador_usuario_id`: ingressos comprados pela API de parceiros (sem
    conta) não aparecem em "Meus ingressos", e um participante nunca vê a lista do
    outro (X03). Mais recentes primeiro.
    """
    linhas = conn.execute(
        """
        select i.id, i.codigo, i.evento_id, i.status, i.canal,
               i.comprador_email, i.comprador_usuario_id, i.preco_centavos,
               i.final_cartao, i.referencia_pagamento, i.check_in_em,
               i.resposta_do_gateway_em, i.criado_em,
               e.organizador_id, e.nome, e.inicio, e.local, e.lotacao,
               e.preco_centavos as evento_preco_centavos, e.status as evento_status,
               e.cancelado_em, e.criado_em as evento_criado_em
          from ingressos i
          join eventos e on e.id = i.evento_id
         where i.comprador_usuario_id = %s
         order by i.criado_em desc, i.id desc
        """,
        (usuario_id,),
    ).fetchall()
    return [
        LinhaDeIngresso(
            ingresso=linha_para_ingresso(linha),
            evento=Evento(
                id=linha["evento_id"],
                organizador_id=linha["organizador_id"],
                nome=linha["nome"],
                inicio=linha["inicio"],
                local=linha["local"],
                lotacao=linha["lotacao"],
                preco_centavos=linha["evento_preco_centavos"],
                status=linha["evento_status"],
                cancelado_em=linha["cancelado_em"],
                criado_em=linha["evento_criado_em"],
            ),
        )
        for linha in linhas
    ]


def _inserir_com_codigo_unico(
    conn,
    *,
    evento: Evento,
    canal: str,
    comprador_email: str | None,
    comprador_usuario_id: str | None,
    final_cartao: str | None,
    referencia: str,
) -> dict[str, Any]:
    """INSERT do ingresso pendente; em colisão de código, sorteia outro e segue.

    O `SAVEPOINT` (`conn.transaction()` aninhado) é o que permite repetir: sem ele,
    uma violação de unicidade abortaria a transação inteira e derrubaria a compra por
    causa de um sorteio — não é o que queremos. A UNIQUE do banco continua sendo quem
    garante o código (R09); o retry só evita perder a compra à toa.
    """
    ultimo_erro: UniqueViolation | None = None
    for _ in range(MAX_TENTATIVAS_DE_CODIGO):
        parametros = (
            identificadores.novo_ingresso_id(),
            identificadores.novo_codigo(),
            evento.id,
            INGRESSO_PENDENTE,
            canal,
            comprador_usuario_id,
            comprador_email,
            evento.preco_centavos,
            final_cartao,
            referencia,
        )
        try:
            with conn.transaction():
                return conn.execute(_SQL_INSERIR, parametros).fetchone()
        except UniqueViolation as erro:  # pragma: no cover — colisão de 8 chars é rara
            ultimo_erro = erro
    raise ultimo_erro  # pragma: no cover


def abrir_compra(
    conn,
    *,
    evento_id: str,
    canal: str,
    comprador_email: str | None = None,
    comprador_usuario_id: str | None = None,
    final_cartao: str | None = None,
) -> ResultadoDaCompra:
    """Abre UMA compra de UM ingresso e devolve o ingresso pendente (R06).

    Contrato (é isto que a vitrine e a API de parceiros consomem):

    1. Trava a linha do evento: `select ... from eventos where id = %s for update`.
       É o que serializa compras simultâneas do MESMO evento e o que faz R07 valer
       sob concorrência (ADR 0002).
    2. Se o evento não existe, está em rascunho ou está cancelado, devolve
       `ResultadoDaCompra(erro=ERRO_EVENTO_INDISPONIVEL)` sem criar nada.
    3. Se `vagas_ocupadas >= lotacao`, devolve `erro=ERRO_ESGOTADO` sem criar nada.
       A contagem e o INSERT acontecem na mesma transação travada — duas compras
       concorrentes não podem ver "tem vaga" ao mesmo tempo.
    4. Cria o ingresso com status `pending`, código único, canal (`web`/`partner`),
       `preco_centavos` = preço VIGENTE do evento (R03) e `referencia_pagamento`
       de `definir_referencia_da_cobranca()`.
    5. Devolve o ingresso. Nada de falar com o gateway aqui: quem avisa o gateway é
       F3, depois que a resposta já saiu (R06).

    A transação é a do CHAMADOR (`with conexao() as conn`): esta função não abre nem
    commita transação nova, só usa a que já está aberta — é o commit do chamador que
    solta a trava do evento.
    """
    # Import tardio (ciclo de importação entre as features da mesma onda).
    from ..eventos.servico import linha_para_evento

    # 1. A TRAVA. O `for update` na linha do evento é o que serializa as compras
    #    deste evento: sem ele, duas compras leem "tem vaga" ao mesmo tempo (R07).
    linha = conn.execute(
        "select * from eventos where id = %s for update",
        (evento_id,),
    ).fetchone()
    if linha is None:
        return ResultadoDaCompra(erro=ERRO_EVENTO_INDISPONIVEL)

    evento = linha_para_evento(linha)

    # 2. Só evento PUBLISHED vende (rascunho e cancelado não) — R02, R11.
    if not evento.esta_a_venda:
        return ResultadoDaCompra(erro=ERRO_EVENTO_INDISPONIVEL)

    # 3. A contagem acontece DEPOIS da trava e ANTES do INSERT, na mesma transação.
    if vagas_ocupadas(conn, evento_id) >= evento.lotacao:
        return ResultadoDaCompra(erro=ERRO_ESGOTADO)

    # 4. Cria o ingresso pendente com o preço vigente congelado (R03) e a referência.
    linha_ingresso = _inserir_com_codigo_unico(
        conn,
        evento=evento,
        canal=canal,
        comprador_email=comprador_email,
        comprador_usuario_id=comprador_usuario_id,
        final_cartao=final_cartao,
        referencia=definir_referencia_da_cobranca(),
    )

    # 5. Nada de gateway aqui: a rota dispara a cobrança depois do commit (ADR 0003).
    return ResultadoDaCompra(ingresso=linha_para_ingresso(linha_ingresso))
