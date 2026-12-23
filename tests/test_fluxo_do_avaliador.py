"""O fluxo do avaliador, de ponta a ponta, dentro da suíte.

Este arquivo não reimplementa o fluxo: ele roda `scripts/fluxo-do-avaliador.sh`, o mesmo
script que o README manda rodar à mão, e confere o veredito. É o teste que pega regressão
**entre** features — cada feature tem os seus testes, mas foi o encontro delas que derrubou
a primeira tentativa do produto.

Por que o sufixo nos nomes: este teste roda depois dos testes de feature (a suíte é
alfabética) e contra o mesmo banco. Sem sufixo, o passo 2 do fluxo encontraria um evento
homônimo deixado por outro teste, e acusaria o que não é defeito.
"""

from __future__ import annotations

import os
import subprocess
import uuid

import pytest

BASE = os.environ.get("BASE_URL", "http://app:8000").rstrip("/")
CHAVE_DE_PARCEIRO = os.environ.get("PARTNER_API_KEY", "catraca-parceiro-local")
SCRIPT = os.environ.get("FLUXO_DO_AVALIADOR", "/scripts/fluxo-do-avaliador.sh")
# De dentro da rede do compose o gateway é `gateway:8099` (na máquina do avaliador, é
# `localhost:8099` — é o padrão do script).
GATEWAY = os.environ.get("GATEWAY_URL", "http://gateway:8099").rstrip("/")


@pytest.mark.lento
def test_fluxo_do_avaliador_passa_inteiro() -> None:
    """Os passos 1 a 16 do brief, com cada resultado esperado conferido pelo script.

    O script leva alguns minutos: ele espera de verdade a resposta tardia do gateway
    liberar a vaga (passo 8) e chegar depois do cancelamento (passos 13 e 14).
    """
    sufixo = f" (fluxo {uuid.uuid4().hex[:6]})"
    ambiente = dict(os.environ, WEB=BASE, KEY=CHAVE_DE_PARCEIRO, SUFIXO=sufixo, GW=GATEWAY)

    resultado = subprocess.run(
        ["bash", SCRIPT],
        env=ambiente,
        capture_output=True,
        text=True,
        timeout=900,
    )
    saida = resultado.stdout + resultado.stderr

    assert resultado.returncode == 0, (
        f"o fluxo do avaliador falhou (exit {resultado.returncode}). Últimas linhas:\n"
        + saida[-6000:]
    )
    assert "falhas: 0" in saida, saida[-6000:]
    assert "Todos os passos passaram." in saida, saida[-6000:]
