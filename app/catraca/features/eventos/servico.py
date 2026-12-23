"""F1 — Eventos: regras de R01, R02, R03 e R04.

INTERFACES CONGELADAS NO ALICERCE (docs/prd.md, seção 9). As assinaturas abaixo não
podem mudar sem uma PR de alicerce e nova avaliação das features que as consomem.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ...dominio.erros import NaoImplementado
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
    raise NaoImplementado("F1: carregar_evento")


def listar_eventos_do_organizador(conn, organizador_id: str) -> list[Evento]:
    """Todos os eventos DESTE organizador, em qualquer status (R13)."""
    raise NaoImplementado("F1: listar_eventos_do_organizador")


def listar_eventos_publicos(conn) -> list[Evento]:
    """Só os publicados e não cancelados — a vitrine e a API de parceiros (R02)."""
    raise NaoImplementado("F1: listar_eventos_publicos")


# --------------------------------------------------------------- escrita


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
    raise NaoImplementado("F1: validar_entrada")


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
    raise NaoImplementado("F1: criar_evento")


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
    * `lotacao` NUNCA pode ficar menor que as vagas ocupadas (R03) — use
      `catraca.features.compra.inventario.vagas_ocupadas` dentro da MESMA transação;
    * mudar o preço não toca em nenhum ingresso já emitido (R03): o preço vigente de
      cada compra vive em `ingressos.preco_centavos`;
    * evento cancelado não pode ser editado (R11).
    """
    raise NaoImplementado("F1: editar_evento")


def publicar_evento(conn, evento_id: str) -> Evento:
    """`draft` -> `published` (R02). Republicar evento publicado é recusado."""
    raise NaoImplementado("F1: publicar_evento")
