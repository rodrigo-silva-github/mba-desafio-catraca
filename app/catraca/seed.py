"""Seed do produto.

No modo padrão cria **dois organizadores e um participante** (requisito do harness) e
pode rodar de novo sem erro: a chave de identidade é o e-mail, e a senha é reescrita a
cada execução, de modo que as credenciais publicadas no README valem sempre — inclusive
depois de um banco reaproveitado.

Roda de três formas:
    python -m catraca.seed                 (dentro do container)
    ./scripts/seed.sh                      (do host, contra o ambiente no ar)
    automaticamente na subida, com CATRACA_SEMEAR=1 (padrão do compose)
"""

from __future__ import annotations

import logging

from .db import conexao
from .dominio import identificadores, senhas
from .dominio.estados import PAPEL_ORGANIZADOR, PAPEL_PARTICIPANTE

log = logging.getLogger("catraca.seed")

SEMENTES = (
    {
        "id": "usr_organizador_a",
        "nome": "Ana Organizadora",
        "email": "ana.organizadora@catraca.dev",
        "senha": "organizador123",
        "papel": PAPEL_ORGANIZADOR,
    },
    {
        "id": "usr_organizador_b",
        "nome": "Bruno Organizador",
        "email": "bruno.organizador@catraca.dev",
        "senha": "organizador123",
        "papel": PAPEL_ORGANIZADOR,
    },
    {
        "id": "usr_participante",
        "nome": "Paula Participante",
        "email": "paula.participante@catraca.dev",
        "senha": "participante123",
        "papel": PAPEL_PARTICIPANTE,
    },
)


def semear() -> dict:
    """Cria/atualiza os usuários da seed. Idempotente por e-mail."""
    criados, atualizados = [], []
    with conexao() as conn:
        for semente in SEMENTES:
            existente = conn.execute(
                "select id, nome, papel from usuarios where lower(email) = lower(%s)",
                (semente["email"],),
            ).fetchone()
            novo_hash = senhas.gerar_hash(semente["senha"])
            if existente:
                conn.execute(
                    """
                    update usuarios
                       set nome = %s, senha_hash = %s, papel = %s
                     where id = %s
                    """,
                    (semente["nome"], novo_hash, semente["papel"], existente["id"]),
                )
                atualizados.append(semente["email"])
            else:
                conn.execute(
                    """
                    insert into usuarios (id, nome, email, senha_hash, papel)
                    values (%s, %s, %s, %s, %s)
                    """,
                    (
                        semente["id"] or identificadores.novo_ingresso_id(),
                        semente["nome"],
                        semente["email"],
                        novo_hash,
                        semente["papel"],
                    ),
                )
                criados.append(semente["email"])
    return {"criados": criados, "atualizados": atualizados}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    resumo = semear()
    print("seed ok")
    print(f"  criados:     {', '.join(resumo['criados']) or '—'}")
    print(f"  atualizados: {', '.join(resumo['atualizados']) or '—'}")
    print("  credenciais: ver a seção Credenciais do README.md")


if __name__ == "__main__":
    main()
