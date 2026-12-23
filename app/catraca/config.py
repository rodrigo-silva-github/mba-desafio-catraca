"""Configuração do produto. Tudo vem do ambiente e tudo tem padrão local."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _texto(nome: str, padrao: str) -> str:
    valor = os.environ.get(nome, "").strip()
    return valor or padrao


def _booleano(nome: str, padrao: bool) -> bool:
    valor = os.environ.get(nome)
    if valor is None or not valor.strip():
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


@dataclass(frozen=True)
class Configuracao:
    """Parâmetros do processo. Congelado: uma instância só, lida do ambiente."""

    database_url: str
    gateway_url: str
    partner_api_key: str
    url_publica: str
    semear_ao_subir: bool
    fuso: str = "America/Sao_Paulo"
    cookie_sessao: str = "catraca_sessao"
    dias_de_sessao: int = 7
    tamanho_do_codigo: int = 8
    segundos_de_espera_do_banco: int = 60


CONFIG = Configuracao(
    database_url=_texto("DATABASE_URL", "postgresql://catraca:catraca@db:5432/catraca"),
    gateway_url=_texto("GATEWAY_URL", "http://gateway:8099"),
    partner_api_key=_texto("PARTNER_API_KEY", "catraca-parceiro-local"),
    url_publica=_texto("URL_PUBLICA", "http://app:8000"),
    semear_ao_subir=_booleano("CATRACA_SEMEAR", False),
    fuso=_texto("TZ", "America/Sao_Paulo"),
)
