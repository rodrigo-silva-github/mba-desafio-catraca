"""F1 — Eventos: regras de R01, R02, R03 e R04.

INTERFACES CONGELADAS NO ALICERCE (docs/prd.md, seção 9). As assinaturas abaixo não
podem mudar sem uma PR de alicerce e nova avaliação das features que as consomem.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ...dominio import identificadores
from ...dominio.erros import ErroDeValidacao, NaoEncontrado
from ...dominio.estados import EVENTO_CANCELADO, EVENTO_PUBLICADO, EVENTO_RASCUNHO
from ...dominio.modelos import Evento

# --------------------------------------------------------------- leitura


def linha_para_evento(linha: dict[str, Any]) -> Evento:
    """Converte uma linha de `eventos` no dataclass Evento. Usado por toda a casa."""
    return Evento(
        id=linha["id"],
        organizador_id=linha["organizador_id"],
        nome=linha["nome"],
        inicio=linha["inicio"],
        local=linha["local"],
        lotacao=linha["lotacao"],
        preco_centavos=linha["preco_centavos"],
        status=linha["status"],
        cancelado_em=linha.get("cancelado_em"),
        criado_em=linha.get("criado_em"),
    )


def carregar_evento(conn, evento_id: str) -> Evento | None:
    """O evento pelo id, ou None. Não filtra por organizador: quem filtra é a guarda."""
    linha = conn.execute(
        "select * from eventos where id = %s",
        (evento_id,),
    ).fetchone()
    return linha_para_evento(linha) if linha else None


def listar_eventos_do_organizador(conn, organizador_id: str) -> list[Evento]:
    """Todos os eventos DESTE organizador, em qualquer status (R13)."""
    linhas = conn.execute(
        """
        select * from eventos
         where organizador_id = %s
         order by criado_em desc, id desc
        """,
        (organizador_id,),
    ).fetchall()
    return [linha_para_evento(linha) for linha in linhas]


def listar_eventos_publicos(conn) -> list[Evento]:
    """Só os publicados e não cancelados — a vitrine e a API de parceiros (R02)."""
    linhas = conn.execute(
        """
        select * from eventos
         where status = %s
         order by inicio, id
        """,
        (EVENTO_PUBLICADO,),
    ).fetchall()
    return [linha_para_evento(linha) for linha in linhas]


# --------------------------------------------------------------- escrita


def _como_utc(momento: datetime | None) -> datetime | None:
    """Normaliza um instante para aware em UTC (naive é tratado como UTC).

    O formulário chega aware no fuso do processo (America/Sao_Paulo) e o banco devolve
    aware em UTC: comparar os dois sem normalizar compara maçãs com laranjas.
    """
    if momento is None:
        return None
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(timezone.utc)


def _e_inteiro(valor: Any) -> bool:
    # `bool` é subclasse de `int`: True jamais vale por uma lotação de 1.
    return isinstance(valor, int) and not isinstance(valor, bool)


def _preenchido(valor: Any) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def validar_entrada(
    *,
    nome: str | None,
    inicio: datetime | None,
    local: str | None,
    lotacao: int | None,
    preco_centavos: int | None,
    agora: datetime | None = None,
) -> None:
    """Valida o que R01 exige, na criação E na edição.

    Regras: nome não vazio; `local` não vazio; `lotacao` inteiro >= 1;
    `preco_centavos` inteiro > 0; `inicio` no FUTURO (comparado com `agora`, que os
    testes injetam; em produção é o instante atual em UTC — cuidado com naive/aware).
    Levanta `ErroDeValidacao` com uma mensagem em português, sem gravar nada.
    """
    if not _preenchido(nome):
        raise ErroDeValidacao("O nome do evento é obrigatório.")
    if not _preenchido(local):
        raise ErroDeValidacao("O local do evento é obrigatório.")
    if not _e_inteiro(lotacao) or lotacao < 1:
        raise ErroDeValidacao("A lotação precisa ser um número inteiro maior que zero.")
    if not _e_inteiro(preco_centavos) or preco_centavos <= 0:
        raise ErroDeValidacao("O preço precisa ser maior que zero.")

    inicio_utc = _como_utc(inicio)
    if inicio_utc is None:
        raise ErroDeValidacao("A data de início é obrigatória.")
    referencia = _como_utc(agora) or datetime.now(timezone.utc)
    if inicio_utc <= referencia:
        raise ErroDeValidacao("A data de início precisa estar no futuro.")


def criar_evento(
    conn,
    organizador_id: str,
    *,
    nome: str,
    inicio: datetime | None,
    local: str,
    lotacao: int | None,
    preco_centavos: int | None,
) -> Evento:
    """Cria o evento sempre como `draft` (R02) e devolve o Evento gravado.

    Os campos chegam como o formulário os entregou (podem ser None ou vazios): a
    validação de R01 acontece aqui, antes de qualquer INSERT.
    """
    validar_entrada(
        nome=nome,
        inicio=inicio,
        local=local,
        lotacao=lotacao,
        preco_centavos=preco_centavos,
    )
    linha = conn.execute(
        """
        insert into eventos
               (id, organizador_id, nome, inicio, local, lotacao, preco_centavos, status)
        values (%s, %s, %s, %s, %s, %s, %s, %s)
        returning *
        """,
        (
            identificadores.novo_evento_id(),
            organizador_id,
            nome.strip(),
            _como_utc(inicio),
            local.strip(),
            lotacao,
            preco_centavos,
            EVENTO_RASCUNHO,
        ),
    ).fetchone()
    return linha_para_evento(linha)


def editar_evento(
    conn,
    evento_id: str,
    *,
    nome: str,
    inicio: datetime | None,
    local: str,
    lotacao: int | None,
    preco_centavos: int | None,
) -> Evento:
    """Edita um evento não cancelado.

    * `inicio` continua tendo de estar no futuro (R01);
    * `lotacao` NUNCA pode ficar menor que as vagas ocupadas (R03) — usa
      `catraca.features.compra.inventario.vagas_ocupadas` na MESMA transação;
    * mudar o preço não toca em nenhum ingresso já emitido (R03): o preço vigente de
      cada compra vive em `ingressos.preco_centavos`;
    * evento cancelado não pode ser editado (R11).
    """
    # A TRAVA. É a MESMA de `abrir_compra` e do cancelamento (ADR 0002), e tem de vir
    # antes de qualquer leitura: sem ela, uma compra que commitasse entre a contagem das
    # vagas ocupadas e a gravação da lotação deixaria a lotação ABAIXO do ocupado — mais
    # ingressos vendidos que lugares (R03). Travar primeiro faz a edição e a compra
    # serializarem: quem chega depois lê o estado de quem commitou.
    linha_travada = conn.execute(
        "select id from eventos where id = %s for update",
        (evento_id,),
    ).fetchone()

    evento = carregar_evento(conn, evento_id)
    if linha_travada is None or evento is None:
        raise NaoEncontrado("Evento não encontrado.")
    if evento.status == EVENTO_CANCELADO:
        raise ErroDeValidacao("Evento cancelado não pode ser editado.")

    validar_entrada(
        nome=nome,
        inicio=inicio,
        local=local,
        lotacao=lotacao,
        preco_centavos=preco_centavos,
    )

    # Vagas ocupadas = pendentes + confirmados (R05), contadas na MESMA transação.
    from ..compra import inventario

    ocupadas = inventario.vagas_ocupadas(conn, evento_id)
    if lotacao < ocupadas:
        raise ErroDeValidacao(
            f"A lotação não pode ficar abaixo das {ocupadas} vaga(s) já ocupada(s)."
        )

    linha = conn.execute(
        """
        update eventos
           set nome = %s, inicio = %s, local = %s, lotacao = %s,
               preco_centavos = %s, atualizado_em = now()
         where id = %s
        returning *
        """,
        (
            nome.strip(),
            _como_utc(inicio),
            local.strip(),
            lotacao,
            preco_centavos,
            evento_id,
        ),
    ).fetchone()
    return linha_para_evento(linha)


def publicar_evento(conn, evento_id: str) -> Evento:
    """`draft` -> `published` (R02). Republicar evento publicado é recusado."""
    evento = carregar_evento(conn, evento_id)
    if evento is None:
        raise NaoEncontrado("Evento não encontrado.")
    if evento.status == EVENTO_CANCELADO:
        raise ErroDeValidacao("Evento cancelado não pode ser publicado.")
    if evento.status != EVENTO_RASCUNHO:
        raise ErroDeValidacao("O evento já está publicado.")

    linha = conn.execute(
        """
        update eventos
           set status = %s, atualizado_em = now()
         where id = %s
        returning *
        """,
        (EVENTO_PUBLICADO, evento_id),
    ).fetchone()
    return linha_para_evento(linha)
