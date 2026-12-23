"""Tipos, estados, erros, ids e senhas — congelados no alicerce do projeto."""

from . import estados, identificadores, modelos, senhas
from .erros import (
    AcessoNegado,
    ChaveInvalida,
    CorpoInvalido,
    ErroDeValidacao,
    ErroDoProduto,
    EventoIndisponivel,
    IngressoNaoEncontrado,
    NaoAutenticado,
    NaoEncontrado,
    NaoImplementado,
    SemVaga,
)

__all__ = [
    "estados",
    "identificadores",
    "modelos",
    "senhas",
    "AcessoNegado",
    "ChaveInvalida",
    "CorpoInvalido",
    "ErroDeValidacao",
    "ErroDoProduto",
    "EventoIndisponivel",
    "IngressoNaoEncontrado",
    "NaoAutenticado",
    "NaoEncontrado",
    "NaoImplementado",
    "SemVaga",
]
