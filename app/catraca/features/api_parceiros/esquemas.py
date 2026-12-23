"""F5 — Modelos do corpo HTTP da API de parceiros.

São modelos só do contrato fixo. A validação de conteúdo (e-mail bem formado e
cartão de 16 dígitos) NÃO mora aqui: ela reusa as regras compartilhadas do produto
(`contas.servico.email_valido` e `pagamentos.cliente.validar_cartao`) para que a API
de parceiros e a vitrine nunca discordem sobre o que é um e-mail ou um cartão válido.
"""

from __future__ import annotations

from pydantic import BaseModel


class CompraRequest(BaseModel):
    """Corpo de `POST /api/partner/events/{eventId}/purchases`.

    Os dois campos são obrigatórios: faltando qualquer um, a construção do modelo
    falha e a rota responde `422 invalid_request` (o contrato fixo).
    """

    buyerEmail: str
    cardNumber: str
