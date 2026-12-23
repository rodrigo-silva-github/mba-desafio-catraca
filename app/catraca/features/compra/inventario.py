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

from ...dominio.erros import NaoImplementado
from ...dominio.estados import EVENTO_CANCELADO, STATUS_QUE_OCUPAM_VAGA
from ...dominio.modelos import Evento, ResultadoDaCompra

# Erros possíveis devolvidos em `ResultadoDaCompra.erro`. São os códigos que a API
# de parceiros publica e que a vitrine usa para escolher a tela.
ERRO_ESGOTADO = "sold_out"
ERRO_EVENTO_INDISPONIVEL = "event_not_available"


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
    from ...dominio import identificadores

    return f"cob_{identificadores.novo_codigo().lower()}"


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

    O código do ingresso é único no banco (`ingressos_codigo_unico`): se houver
    colisão, gere outro e siga (é sorteio, não é erro).
    """
    raise NaoImplementado("F4: abrir_compra")
