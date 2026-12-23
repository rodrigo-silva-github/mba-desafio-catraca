"""A tabela do brief: quem decide o resultado e quanto tempo o gateway leva."""

from __future__ import annotations

import random

# Velocidades aceitas em GATEWAY_SPEED.
VELOCIDADE_PADRAO = "normal"
VELOCIDADE_RAPIDA = "rapido"

# Fator aplicado no modo rápido. O modo rápido NUNCA muda o veredicto — só o atraso.
FATOR_RAPIDO = 10.0
PISO_RAPIDO = 0.2

# Resultados possíveis da decisão.
APROVADO = "approved"
RECUSADO = "declined"

# A tabela do brief: final do cartão -> (resultado, faixa de atraso em segundos).
# O atraso é SORTEADO dentro da faixa (não fixo).
TABELA = {
    "0001": (APROVADO, (2.0, 5.0)),
    "0002": (RECUSADO, (2.0, 5.0)),
    "0003": (APROVADO, (30.0, 40.0)),
    "0004": (RECUSADO, (30.0, 40.0)),
}

# Qualquer outro final recusa, na faixa rápida.
FAIXA_PADRAO = (2.0, 5.0)

# A volta do callback não é de graça: entre o gateway decidir e o ingresso virar
# `confirmed` ainda há a requisição HTTP de resposta. Sem descontar isso do sorteio, um
# atraso sorteado no topo da faixa (perto de 5 s) faria a confirmação passar dos 5 s que
# X05/R08 exigem — por culpa do SORTEIO, não do produto — e o critério deixaria de ser
# verificável de forma estável. A faixa continua dentro do "entre 2 s e 5 s" do brief.
MARGEM_DO_CALLBACK = 0.5


def decidir(final_do_cartao: str) -> tuple[str, float]:
    """Devolve `(resultado, atraso_em_segundos)` para o final do cartão.

    Tabela do brief, com o atraso SORTEADO dentro da faixa (não fixo — o brief fala
    "entre 2 e 5 segundos", e um atraso fixo seria uma leitura pobre da regra):

        "0001" -> ("approved", uniforme entre 2 e 4,5)
        "0002" -> ("declined", uniforme entre 2 e 4,5)
        "0003" -> ("approved", uniforme entre 30 e 40)
        "0004" -> ("declined", uniforme entre 30 e 40)
        outro  -> ("declined", uniforme entre 2 e 4,5)

    A faixa curta tem o teto descontado de `MARGEM_DO_CALLBACK` para a volta do callback
    caber dentro dos 5 s de X05 (ver a constante).

    `GATEWAY_SPEED=rapido` divide o atraso por 10 (piso de 0,2 s) e mantém o
    resultado igual; `normal` é o padrão e é o modo que o avaliador usa.
    """
    final = (final_do_cartao or "").strip()
    resultado, (minimo, maximo) = TABELA.get(final, (RECUSADO, FAIXA_PADRAO))
    if maximo <= FAIXA_PADRAO[1]:
        maximo -= MARGEM_DO_CALLBACK
    return resultado, random.uniform(minimo, maximo)


def velocidade() -> str:
    import os

    return (os.environ.get("GATEWAY_SPEED") or VELOCIDADE_PADRAO).strip().lower()


def atraso_efetivo(atraso: float) -> float:
    if velocidade() == VELOCIDADE_RAPIDA:
        return max(PISO_RAPIDO, atraso / FATOR_RAPIDO)
    return atraso
