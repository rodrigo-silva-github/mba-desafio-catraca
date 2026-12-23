"""Fumaça do ambiente: o produto está de pé, com a seed carregada e as três rotas vivas.

Este teste não pertence a nenhuma feature — ele é do alicerce, e é o primeiro que
quebra quando o harness está errado.
"""

from __future__ import annotations

import httpx

from apoio import ORGANIZADOR_A, ORGANIZADOR_B, PARTICIPANTE


def test_o_produto_responde(base_url: str) -> None:
    resposta = httpx.get(f"{base_url}/saude", timeout=10.0)
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "ok"


def test_a_vitrine_responde(base_url: str) -> None:
    resposta = httpx.get(base_url, timeout=10.0)
    assert resposta.status_code == 200
    assert "Catraca" in resposta.text


def test_a_seed_tem_dois_organizadores_e_um_participante(banco) -> None:
    linhas = banco("select email, papel from usuarios order by email")
    papeis = {linha["email"]: linha["papel"] for linha in linhas}
    for email, _ in (ORGANIZADOR_A, ORGANIZADOR_B):
        assert papeis.get(email) == "organizador", f"{email} não é organizador da seed"
    assert papeis.get(PARTICIPANTE[0]) == "participante"


def test_as_credenciais_da_seed_entram(http: httpx.Client) -> None:
    for email, senha in (ORGANIZADOR_A, ORGANIZADOR_B, PARTICIPANTE):
        resposta = http.post("/entrar", data={"email": email, "senha": senha})
        assert resposta.status_code == 303, f"{email} não entrou: {resposta.status_code}"


def test_a_api_de_parceiros_recusa_sem_chave(api_sem_chave: httpx.Client) -> None:
    resposta = api_sem_chave.get("/api/partner/events")
    assert resposta.status_code == 401, "a API de parceiros tem de exigir X-Api-Key"


def test_o_gateway_simulado_esta_no_ar(url_do_gateway: str) -> None:
    resposta = httpx.get(f"{url_do_gateway}/saude", timeout=10.0)
    assert resposta.status_code == 200
