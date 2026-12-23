"""Ponto de composição entre features que se penduram na mesma página.

A página de gestão do evento (R04) é de F1, mas o painel é de F8, o check-in é de F6 e
o botão de cancelar é de F7. Em vez de as três features disputarem `gestao.html`, cada
uma é dona de um PEDADO de template (`_painel.html`, `_checkin.html`,
`_cancelamento.html`) e este módulo junta o que elas fornecem.

Enquanto a feature responsável não existe, a peça volta como None e o pedaço não é
renderizado — a página continua funcionando, e o bloco aparece sozinho quando a
feature chega. É o que permite a onda 4 (F7 e F8) ser paralela.
"""

from __future__ import annotations

import logging

from .dominio.erros import NaoImplementado
from .dominio.modelos import Evento, Painel

log = logging.getLogger("catraca.composicao")


def painel_do_evento(conn, evento: Evento) -> Painel | None:
    """O painel de R12, ou None enquanto F8 não estiver na main."""
    from .features.painel import servico as painel

    try:
        return painel.calcular_painel(conn, evento)
    except NaoImplementado:
        return None
    except Exception:
        log.warning("falha ao calcular o painel do evento %s", evento.id, exc_info=True)
        return None
