"""F3 — O lado do produto que conversa com o gateway de pagamento simulado.

O gateway é um serviço externo (serviço `gateway` do compose). O produto nunca decide
o resultado de um pagamento: ele pede a cobrança e espera o callback.
"""

from __future__ import annotations

from ...dominio.erros import NaoImplementado
from ...dominio.modelos import Evento, Ingresso

# Rota interna do produto que recebe a resposta do gateway.
CAMINHO_DO_CALLBACK = "/internos/pagamentos/callback"


def validar_cartao(numero: str | None) -> str | None:
    """Só aceita 16 dígitos; devolve os 16 dígitos ou None se o formato é inválido.

    Fora disso a compra é rejeitada ANTES de criar o ingresso — a validação de
    formato não é do gateway, é do produto.
    """
    raise NaoImplementado("F3: validar_cartao")


def solicitar_cobranca(ingresso: Ingresso, evento: Evento) -> None:
    """Pede a cobrança ao gateway SIMULADO, sem bloquear a resposta ao comprador (R06).

    Manda `referencia`, `valor_centavos`, `final_cartao` e a URL de callback para
    `{CONFIG.url_publica}{CAMINHO_DO_CALLBACK}`.

    A chamada NÃO pode atrasar a resposta HTTP da compra: o gateway responde na hora
    que agendou, e a decisão chega depois, por callback. Se o gateway estiver fora,
    a compra continua pendente e o produto não quebra — registre e siga.
    """
    raise NaoImplementado("F3: solicitar_cobranca")
