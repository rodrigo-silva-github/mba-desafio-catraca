"""Tipos do domínio — congelados no alicerce. Nenhuma feature os redefine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Usuario:
    id: str
    nome: str
    email: str
    papel: str
    criado_em: datetime | None = None

    @property
    def e_organizador(self) -> bool:
        from .estados import PAPEL_ORGANIZADOR

        return self.papel == PAPEL_ORGANIZADOR

    @property
    def e_participante(self) -> bool:
        from .estados import PAPEL_PARTICIPANTE

        return self.papel == PAPEL_PARTICIPANTE


@dataclass(frozen=True)
class Evento:
    id: str
    organizador_id: str
    nome: str
    inicio: datetime
    local: str
    lotacao: int
    preco_centavos: int
    status: str
    cancelado_em: datetime | None = None
    criado_em: datetime | None = None

    @property
    def esta_a_venda(self) -> bool:
        """Publicado e não cancelado: o único estado que aparece e vende (R02)."""
        from .estados import EVENTO_PUBLICADO

        return self.status == EVENTO_PUBLICADO


@dataclass(frozen=True)
class Ingresso:
    id: str
    codigo: str
    evento_id: str
    status: str
    canal: str
    preco_centavos: int
    comprador_email: str | None = None
    comprador_usuario_id: str | None = None
    final_cartao: str | None = None
    referencia_pagamento: str | None = None
    check_in_em: datetime | None = None
    resposta_do_gateway_em: datetime | None = None
    criado_em: datetime | None = None

    @property
    def passou_pelo_check_in(self) -> bool:
        """Check-in não é status: é informação à parte (R10, R12)."""
        return self.check_in_em is not None


@dataclass(frozen=True)
class Painel:
    """As seis contas de R12, calculadas a partir dos ingressos do evento."""

    confirmados: int
    pendentes: int
    check_ins: int
    vagas_disponiveis: int
    receita_centavos: int
    estornados: int


@dataclass(frozen=True)
class ResultadoDaCompra:
    """O que `abrir_compra` devolve, para vitrine e API de parceiros falarem igual."""

    ingresso: Ingresso | None = None
    erro: str | None = None

    @property
    def deu_certo(self) -> bool:
        return self.ingresso is not None


@dataclass(frozen=True)
class LinhaDeIngresso:
    """Um ingresso com o evento dele — o que "Meus ingressos" e o painel percorrem."""

    ingresso: Ingresso
    evento: Evento
