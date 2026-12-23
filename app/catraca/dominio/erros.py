"""Erros do domínio. Cada um tem um lugar previsível na resposta HTTP."""

from __future__ import annotations


class ErroDoProduto(Exception):
    """Base de tudo que o produto levanta de propósito."""

    status_http = 400
    codigo = "erro"


class NaoImplementado(ErroDoProduto):
    """Ainda não implementado nesta onda. Serve de andaime para as features."""

    status_http = 501
    codigo = "nao_implementado"


class ErroDeValidacao(ErroDoProduto):
    """Entrada inválida (R01: data no passado, lotação, preço…)."""

    status_http = 400
    codigo = "validacao"


class NaoAutenticado(ErroDoProduto):
    """Sem sessão válida."""

    status_http = 401
    codigo = "nao_autenticado"


class AcessoNegado(ErroDoProduto):
    """Sessão válida, papel errado, ou recurso de outro organizador (R13)."""

    status_http = 403
    codigo = "acesso_negado"


class NaoEncontrado(ErroDoProduto):
    """Recurso inexistente — ou que não pode ser revelado a quem pergunta."""

    status_http = 404
    codigo = "nao_encontrado"


class SemVaga(ErroDoProduto):
    """Não há vaga disponível (R07)."""

    status_http = 409
    codigo = "sold_out"


class EventoIndisponivel(ErroDoProduto):
    """Evento inexistente, em rascunho ou cancelado (R02, R11)."""

    status_http = 404
    codigo = "event_not_available"


# ------------------------------------------------ contrato fixo da API de parceiros


class ChaveInvalida(ErroDoProduto):
    """Sem `X-Api-Key` ou com chave diferente da do ambiente."""

    status_http = 401
    codigo = "unauthorized"


class CorpoInvalido(ErroDoProduto):
    """Campo faltando, e-mail malformado ou cartão fora de 16 dígitos."""

    status_http = 422
    codigo = "invalid_request"


class IngressoNaoEncontrado(ErroDoProduto):
    """`GET /api/partner/tickets/{ticketId}` de um id que não existe."""

    status_http = 404
    codigo = "ticket_not_found"
