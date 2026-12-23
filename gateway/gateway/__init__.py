"""Gateway de pagamento simulado — o serviço externo do desafio.

Regras do brief, que são o contrato deste serviço:

    final 0001 -> aprovado, resposta entre 2 e 5 segundos
    final 0002 -> recusado, resposta entre 2 e 5 segundos
    final 0003 -> aprovado, resposta entre 30 e 40 segundos
    final 0004 -> recusado, resposta entre 30 e 40 segundos
    outro final -> recusado, resposta entre 2 e 5 segundos

O número do cartão tem 16 dígitos; fora disso, o produto rejeita a compra ANTES de
criar o ingresso (essa validação é do produto, não do gateway).

Este serviço existe como processo separado de propósito: é a única forma honesta de a
resposta ser assíncrona de verdade — o produto pede a cobrança, recebe um aceite
imediato e vai cuidar da vida; a decisão chega depois, por callback.
"""

__all__ = ["main"]
