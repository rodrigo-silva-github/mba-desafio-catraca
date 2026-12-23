"""Vocabulário de estado do sistema — congelado no alicerce.

Na interface aparece o rótulo (pt-BR); na API e no banco, o valor. Qualquer feature
que fale de status usa estas constantes, nunca uma string solta.
"""

from __future__ import annotations

# ---------------------------------------------------------------- evento (R02)

EVENTO_RASCUNHO = "draft"
EVENTO_PUBLICADO = "published"
EVENTO_CANCELADO = "cancelled"

EVENTOS_VALIDOS = (EVENTO_RASCUNHO, EVENTO_PUBLICADO, EVENTO_CANCELADO)

ROTULO_DO_EVENTO = {
    EVENTO_RASCUNHO: "Rascunho",
    EVENTO_PUBLICADO: "Publicado",
    EVENTO_CANCELADO: "Cancelado",
}

# --------------------------------------------------------------- ingresso (R06, R08, R11)

INGRESSO_PENDENTE = "pending"
INGRESSO_CONFIRMADO = "confirmed"
INGRESSO_RECUSADO = "declined"
INGRESSO_CANCELADO = "cancelled"
INGRESSO_ESTORNADO = "refunded"

INGRESSOS_VALIDOS = (
    INGRESSO_PENDENTE,
    INGRESSO_CONFIRMADO,
    INGRESSO_RECUSADO,
    INGRESSO_CANCELADO,
    INGRESSO_ESTORNADO,
)

ROTULO_DO_INGRESSO = {
    INGRESSO_PENDENTE: "Pendente",
    INGRESSO_CONFIRMADO: "Confirmado",
    INGRESSO_RECUSADO: "Recusado",
    INGRESSO_CANCELADO: "Cancelado",
    INGRESSO_ESTORNADO: "Estornado",
}

# Status que OCUPAM vaga (R05): pendentes mais confirmados.
STATUS_QUE_OCUPAM_VAGA = (INGRESSO_PENDENTE, INGRESSO_CONFIRMADO)

# ------------------------------------------------------------------- canais (R06)

CANAL_WEB = "web"
CANAL_PARCEIRO = "partner"

# ------------------------------------------------------------------ papéis

PAPEL_PARTICIPANTE = "participante"
PAPEL_ORGANIZADOR = "organizador"
PAPEIS_VALIDOS = (PAPEL_PARTICIPANTE, PAPEL_ORGANIZADOR)

# ------------------------------------------------------------- textos fixos

MENSAGEM_ESGOTADO = "Ingressos esgotados"
MENSAGEM_EVENTO_CANCELADO = "Evento cancelado"

MENSAGEM_CHECKIN_INVALIDO = "Ingresso inválido para este evento"
MENSAGEM_CHECKIN_NAO_CONFIRMADO = "Ingresso não confirmado"
MENSAGEM_CHECKIN_JA_UTILIZADO = "Ingresso já utilizado"
MENSAGEM_CHECKIN_LIBERADO = "Entrada liberada"

# A ordem importa: a primeira situação verdadeira define a mensagem (R10).
MENSAGENS_DE_CHECKIN_EM_ORDEM = (
    MENSAGEM_CHECKIN_INVALIDO,
    MENSAGEM_EVENTO_CANCELADO,
    MENSAGEM_CHECKIN_NAO_CONFIRMADO,
    MENSAGEM_CHECKIN_JA_UTILIZADO,
    MENSAGEM_CHECKIN_LIBERADO,
)
