"""F1 — Eventos: criação, edição, publicação e listagem (R01, R02, R03, R04).

Os testes vêm em dois níveis, de propósito:

* **Camada de serviço, contra o banco de verdade** (sem marcador). Falam com
  `catraca.features.eventos.servico` usando uma conexão real (a mesma `DATABASE_URL`
  do compose) e leem/gravam no banco real. É necessário porque, nesta onda, as rotas
  de gestão dependem de **F2** (`exigir_organizador`): enquanto F2 não estiver na
  `main`, a tela de login devolve 501 e não há como criar/editar/publicar pela URL.
  Nada aqui é mock — é o mesmo código que o produto roda, contra o banco do produto.

* **Fluxo HTTP completo** (`@pytest.mark.integra`). Criam, entram, editam e publicam
  pela tela do organizador, usando os atalhos de `apoio.py`. **Só passam depois que a
  onda 1 (F1 + F2 + F3) estiver na `main`** — no worktree isolado de F1 eles falham de
  propósito porque `exigir_organizador` ainda levanta `NaoImplementado` e
  `GET /api/partner/events` responde 501/404.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row

# O código do produto é montado de `./app` em `/srv/app` (compose.yaml). O container de
# testes não traz o app no PYTHONPATH, então apontamos para o checkout para exercitar a
# camada de serviço de verdade.
sys.path.insert(0, "/srv/app")

from catraca.dominio.erros import ErroDeValidacao, NaoEncontrado  # noqa: E402
from catraca.dominio.estados import (  # noqa: E402
    EVENTO_CANCELADO,
    EVENTO_PUBLICADO,
    EVENTO_RASCUNHO,
)
from catraca.features.eventos import servico  # noqa: E402

from apoio import criar_evento, inicio_padrao, publicar  # noqa: E402

URL_DO_BANCO = os.environ.get(
    "DATABASE_URL", "postgresql://catraca:***@db:5432/catraca"
)
ORGANIZADOR_A = "usr_organizador_a"
ORGANIZADOR_B = "usr_organizador_b"


# ------------------------------------------------------------------ utilidades


def _nome(rotulo: str) -> str:
    """Um nome único por teste: a suíte pode rodar contra um banco já usado."""
    return f"{rotulo} {uuid.uuid4().hex[:8]}"


def _futuro(dias: int = 30, hora: int = 21) -> datetime:
    momento = datetime.now(timezone.utc) + timedelta(days=dias)
    return momento.replace(hour=hora, minute=0, second=0, microsecond=0)


def _passado(dias: int = 1) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=dias)


@pytest.fixture()
def conexao():
    """Uma conexão real com o banco do produto, para exercitar `servico` diretamente."""
    con = psycopg.connect(URL_DO_BANCO, row_factory=dict_row, autocommit=True)
    try:
        yield con
    finally:
        con.close()


def _emitir_ingresso(banco, evento_id: str, *, status: str = "pending", preco_centavos: int = 10000) -> str:
    """Grava um ingresso do evento direto no banco e devolve o código.

    F4 (que cria o ingresso de verdade em `abrir_compra`) é a onda 2; para exercitar
    R03 (lotação x vagas ocupadas) e R05 (vaga ocupada = pendente + confirmado) aqui,
    a vaga é ocupada por uma linha real na tabela `ingressos`.
    """
    codigo = uuid.uuid4().hex[:8].upper()
    banco.executar(
        "insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos)"
        " values (%s, %s, %s, %s, 'web', %s)",
        (f"tkt_{uuid.uuid4().hex[:6]}", codigo, evento_id, status, preco_centavos),
    )
    return codigo


# --------------------------------------------------------------- F1-C1 (R01, R02)


def test_f1_c1_criar_grava_rascunho(conexao, banco) -> None:
    nome = _nome("Rascunho")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Porão",
        lotacao=2,
        preco_centavos=10000,
    )
    assert evento.status == EVENTO_RASCUNHO
    linha = banco.um(
        "select status, lotacao, preco_centavos from eventos where id = %s",
        (evento.id,),
    )
    assert linha["status"] == EVENTO_RASCUNHO
    assert linha["lotacao"] == 2
    assert linha["preco_centavos"] == 10000


def test_f1_c1_rascunho_fora_da_listagem_publica_e_da_vitrine(conexao, base_url) -> None:
    nome = _nome("ForaDaVitrine")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Bar do Zé",
        lotacao=10,
        preco_centavos=10000,
    )
    assert evento.id not in {e.id for e in servico.listar_eventos_publicos(conexao)}

    resposta = httpx.get(f"{base_url}/", timeout=10.0)
    assert resposta.status_code == 200
    assert nome not in resposta.text


# ------------------------------------------------------------------ F1-C2 (R01)


def test_f1_c2_data_no_passado_rejeitada_na_criacao(conexao, banco) -> None:
    nome = _nome("Passado")
    with pytest.raises(ErroDeValidacao):
        servico.criar_evento(
            conexao,
            ORGANIZADOR_A,
            nome=nome,
            inicio=_passado(),
            local="Bar",
            lotacao=1,
            preco_centavos=1000,
        )
    assert banco.um("select count(*) as n from eventos where nome = %s", (nome,))["n"] == 0


def test_f1_c2_data_no_passado_rejeitada_na_edicao(conexao, banco) -> None:
    nome = _nome("EditarPassado")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=2,
        preco_centavos=10000,
    )
    with pytest.raises(ErroDeValidacao):
        servico.editar_evento(
            conexao,
            evento.id,
            nome=nome,
            inicio=_passado(),
            local="Bar",
            lotacao=2,
            preco_centavos=10000,
        )
    linha = banco.um("select inicio from eventos where id = %s", (evento.id,))
    assert linha["inicio"] == evento.inicio  # nada mudou


def test_validar_entrada_recusa_campos_vazios_e_aceita_valido() -> None:
    agora = datetime.now(timezone.utc)
    futuro = agora + timedelta(days=1)
    with pytest.raises(ErroDeValidacao):
        servico.validar_entrada(
            nome="   ", inicio=futuro, local="Bar", lotacao=1, preco_centavos=100, agora=agora
        )
    with pytest.raises(ErroDeValidacao):
        servico.validar_entrada(
            nome="Festa", inicio=futuro, local="", lotacao=1, preco_centavos=100, agora=agora
        )
    # caso válido: não levanta
    servico.validar_entrada(
        nome="Festa", inicio=futuro, local="Bar", lotacao=1, preco_centavos=100, agora=agora
    )


# ------------------------------------------------------------------ F1-C3 (R01)


@pytest.mark.parametrize(
    ("lotacao", "preco_centavos"),
    [(0, 10000), (5, 0), (-1, 10000)],
)
def test_f1_c3_lotacao_ou_preco_invalidos_rejeitados(conexao, banco, lotacao, preco_centavos) -> None:
    nome = _nome("Invalido")
    with pytest.raises(ErroDeValidacao):
        servico.criar_evento(
            conexao,
            ORGANIZADOR_A,
            nome=nome,
            inicio=_futuro(),
            local="Bar",
            lotacao=lotacao,
            preco_centavos=preco_centavos,
        )
    assert banco.um("select count(*) as n from eventos where nome = %s", (nome,))["n"] == 0


# --------------------------------------------------------------- F1-C4 (R02)


def test_f1_c4_publicar_torna_publicado_e_aparece_na_vitrine(conexao, banco, base_url) -> None:
    nome = _nome("Publicado")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=5,
        preco_centavos=10000,
    )
    publicado = servico.publicar_evento(conexao, evento.id)
    assert publicado.status == EVENTO_PUBLICADO
    assert banco.um("select status from eventos where id = %s", (evento.id,))["status"] == EVENTO_PUBLICADO
    assert evento.id in {e.id for e in servico.listar_eventos_publicos(conexao)}

    resposta = httpx.get(f"{base_url}/", timeout=10.0)
    assert resposta.status_code == 200
    assert nome in resposta.text


def test_publicar_evento_ja_publicado_e_recusado(conexao) -> None:
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=_nome("Republicar"),
        inicio=_futuro(),
        local="Bar",
        lotacao=3,
        preco_centavos=10000,
    )
    servico.publicar_evento(conexao, evento.id)
    with pytest.raises(ErroDeValidacao):
        servico.publicar_evento(conexao, evento.id)


def test_listar_eventos_publicos_vem_ordenado_por_inicio(conexao) -> None:
    cedo = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=_nome("Cedo"),
        inicio=_futuro(dias=10),
        local="Bar",
        lotacao=3,
        preco_centavos=10000,
    )
    tarde = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=_nome("Tarde"),
        inicio=_futuro(dias=20),
        local="Bar",
        lotacao=3,
        preco_centavos=10000,
    )
    servico.publicar_evento(conexao, cedo.id)
    servico.publicar_evento(conexao, tarde.id)

    ids = [e.id for e in servico.listar_eventos_publicos(conexao)]
    assert ids.index(cedo.id) < ids.index(tarde.id)


# --------------------------------------------------------------- F1-C5 (R03)


def test_f1_c5_reduzir_lotacao_abaixo_do_ocupado_rejeitado_e_aumentar_aceito(conexao, banco) -> None:
    nome = _nome("Lotacao")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=2,
        preco_centavos=10000,
    )
    servico.publicar_evento(conexao, evento.id)
    _emitir_ingresso(banco, evento.id, status="pending")
    _emitir_ingresso(banco, evento.id, status="confirmed")

    with pytest.raises(ErroDeValidacao):
        servico.editar_evento(
            conexao,
            evento.id,
            nome=nome,
            inicio=_futuro(),
            local="Bar",
            lotacao=1,
            preco_centavos=10000,
        )
    assert banco.um("select lotacao from eventos where id = %s", (evento.id,))["lotacao"] == 2

    aumentado = servico.editar_evento(
        conexao,
        evento.id,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=3,
        preco_centavos=10000,
    )
    assert aumentado.lotacao == 3


# --------------------------------------------------------------- F1-C6 (R03)


def test_f1_c6_mudar_preco_nao_altera_ingresso_ja_emitido(conexao, banco) -> None:
    nome = _nome("Preco")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=2,
        preco_centavos=10000,
    )
    codigo = _emitir_ingresso(banco, evento.id, status="confirmed", preco_centavos=10000)

    servico.editar_evento(
        conexao,
        evento.id,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=2,
        preco_centavos=15000,
    )

    # o preço do evento mudou (uma compra nova leria 15000)...
    assert banco.um("select preco_centavos from eventos where id = %s", (evento.id,))["preco_centavos"] == 15000
    # ...mas o ingresso já emitido guarda o preço vigente da compra (R03).
    assert banco.um("select preco_centavos from ingressos where codigo = %s", (codigo,))["preco_centavos"] == 10000


# ------------------------------------------------------------- R11, R13, leitura


def test_evento_cancelado_nao_pode_ser_editado(conexao, banco) -> None:
    nome = _nome("Cancelado")
    evento = servico.criar_evento(
        conexao,
        ORGANIZADOR_A,
        nome=nome,
        inicio=_futuro(),
        local="Bar",
        lotacao=3,
        preco_centavos=10000,
    )
    banco.executar(
        "update eventos set status = %s, cancelado_em = now() where id = %s",
        (EVENTO_CANCELADO, evento.id),
    )
    with pytest.raises(ErroDeValidacao):
        servico.editar_evento(
            conexao,
            evento.id,
            nome=nome,
            inicio=_futuro(),
            local="Bar",
            lotacao=3,
            preco_centavos=10000,
        )


def test_listar_do_organizador_so_ve_os_proprios_eventos(conexao) -> None:
    evento_a = servico.criar_evento(
        conexao, ORGANIZADOR_A, nome=_nome("DeA"), inicio=_futuro(), local="Bar", lotacao=2, preco_centavos=10000
    )
    evento_b = servico.criar_evento(
        conexao, ORGANIZADOR_B, nome=_nome("DeB"), inicio=_futuro(), local="Bar", lotacao=2, preco_centavos=10000
    )
    ids_do_a = {e.id for e in servico.listar_eventos_do_organizador(conexao, ORGANIZADOR_A)}
    assert evento_a.id in ids_do_a
    assert evento_b.id not in ids_do_a


def test_carregar_evento_inexistente_devolve_none(conexao) -> None:
    assert servico.carregar_evento(conexao, "evt_naoexiste") is None


def test_carregar_evento_devolve_o_evento_gravado(conexao) -> None:
    evento = servico.criar_evento(
        conexao, ORGANIZADOR_A, nome=_nome("Carregar"), inicio=_futuro(), local="Bar", lotacao=2, preco_centavos=10000
    )
    carregado = servico.carregar_evento(conexao, evento.id)
    assert carregado is not None and carregado.id == evento.id and carregado.nome == evento.nome


def test_listar_do_organizador_mais_recentes_primeiro(conexao, banco) -> None:
    """O mais recente vem primeiro, e a ordem não muda entre chamadas.

    O teste NÃO pode depender do relógio: no Postgres, `now()` é o instante de início da
    transação, medido em milissegundos. Medi no banco deste projeto — em autocommit, 3 de
    4 inserts seguidos nascem com o mesmo `criado_em`, e dentro de uma transação 50 de 50
    empatam. Com empate, a ordenação cai no desempate por `id`, que é aleatório, e o teste
    falhava de vez em quando. Aqui os instantes são fixados à mão, e o que se verifica é a
    ORDEM — que é o que a listagem promete.
    """
    antigo = servico.criar_evento(
        conexao, ORGANIZADOR_A, nome=_nome("Antigo"), inicio=_futuro(), local="Bar", lotacao=2, preco_centavos=10000
    )
    recente = servico.criar_evento(
        conexao, ORGANIZADOR_A, nome=_nome("Recente"), inicio=_futuro(), local="Bar", lotacao=2, preco_centavos=10000
    )

    agora = datetime.now(timezone.utc)
    banco.executar("update eventos set criado_em = %s where id = %s", (agora - timedelta(hours=1), antigo.id))
    banco.executar("update eventos set criado_em = %s where id = %s", (agora, recente.id))

    primeira = [e.id for e in servico.listar_eventos_do_organizador(conexao, ORGANIZADOR_A)]
    segunda = [e.id for e in servico.listar_eventos_do_organizador(conexao, ORGANIZADOR_A)]

    assert primeira.index(recente.id) < primeira.index(antigo.id)
    # E a ordem é estável entre chamadas: nada de ordenação que varia de request para request.
    assert primeira == segunda


@pytest.mark.parametrize("campo", ["nome", "local", "lotacao", "preco_centavos", "inicio"])
def test_validar_entrada_rejeita_campo_ausente(conexao, banco, campo) -> None:
    nome = _nome("Ausente")
    campos = {
        "nome": nome,
        "inicio": _futuro(),
        "local": "Bar",
        "lotacao": 2,
        "preco_centavos": 10000,
    }
    campos[campo] = None
    with pytest.raises(ErroDeValidacao):
        servico.criar_evento(conexao, ORGANIZADOR_A, **campos)
    assert banco.um("select count(*) as n from eventos where nome = %s", (nome,))["n"] == 0


def test_publicar_evento_cancelado_e_recusado(conexao, banco) -> None:
    evento = servico.criar_evento(
        conexao, ORGANIZADOR_A, nome=_nome("CanceladoPub"), inicio=_futuro(), local="Bar", lotacao=2, preco_centavos=10000
    )
    banco.executar("update eventos set status = %s where id = %s", (EVENTO_CANCELADO, evento.id))
    with pytest.raises(ErroDeValidacao):
        servico.publicar_evento(conexao, evento.id)


def test_editar_e_publicar_evento_inexistente_levantam_nao_encontrado(conexao) -> None:
    with pytest.raises(NaoEncontrado):
        servico.editar_evento(
            conexao, "evt_inexistente", nome="X", inicio=_futuro(), local="Bar", lotacao=1, preco_centavos=100
        )
    with pytest.raises(NaoEncontrado):
        servico.publicar_evento(conexao, "evt_inexistente")


# ---------------------------------------------------- fluxo HTTP (integra — onda 1)

# Tudo abaixo passa pela tela do organizador e, portanto, por F2 (`exigir_organizador`)
# e (no item da API) por F5. Só passa com a onda 1 inteira na `main`; no worktree
# isolado de F1 o login devolve 501 e estas rotas não chegam a ser exercitadas.


@pytest.mark.integra
def test_f1_c1_c4_fluxo_http_do_organizador(organizador_a, banco, base_url) -> None:
    nome = _nome("HTTP")
    evento_id = criar_evento(organizador_a, nome=nome, local="Porão", lotacao=2, preco="100.00")

    linha = banco.um("select status, preco_centavos from eventos where id = %s", (evento_id,))
    assert linha["status"] == EVENTO_RASCUNHO
    assert linha["preco_centavos"] == 10000
    assert nome not in httpx.get(f"{base_url}/", timeout=10.0).text

    assert publicar(organizador_a, evento_id).status_code == 303
    assert banco.um("select status from eventos where id = %s", (evento_id,))["status"] == EVENTO_PUBLICADO
    assert nome in httpx.get(f"{base_url}/", timeout=10.0).text


@pytest.mark.integra
def test_f1_c2_c3_http_recusam_400_sem_gravar(organizador_a, banco) -> None:
    nome = _nome("HTTPInvalido")
    resposta = organizador_a.post(
        "/organizador/eventos",
        data={"nome": nome, "inicio": "2020-01-01T20:00", "local": "Bar", "lotacao": "1", "preco": "10.00"},
    )
    assert resposta.status_code == 400
    assert banco.um("select count(*) as n from eventos where nome = %s", (nome,))["n"] == 0

    sem_vaga = _nome("HTTPSemVaga")
    resposta = organizador_a.post(
        "/organizador/eventos",
        data={"nome": sem_vaga, "inicio": inicio_padrao(), "local": "Bar", "lotacao": "0", "preco": "10.00"},
    )
    assert resposta.status_code == 400
    assert banco.um("select count(*) as n from eventos where nome = %s", (sem_vaga,))["n"] == 0


@pytest.mark.integra
def test_f1_c2_edicao_http_devolve_400_e_nao_altera(organizador_a, banco) -> None:
    nome = _nome("EdicaoHTTP")
    evento_id = criar_evento(organizador_a, nome=nome, lotacao=2)
    inicio_antes = banco.um("select inicio from eventos where id = %s", (evento_id,))["inicio"]
    resposta = organizador_a.post(
        f"/organizador/eventos/{evento_id}/editar",
        data={"nome": nome, "inicio": "2020-01-01T20:00", "local": "Bar", "lotacao": "2", "preco": "100.00"},
    )
    assert resposta.status_code == 400
    assert banco.um("select inicio from eventos where id = %s", (evento_id,))["inicio"] == inicio_antes


@pytest.mark.integra
def test_f1_c5_edicao_http_respeita_vagas_ocupadas(organizador_a, banco) -> None:
    nome = _nome("C5HTTP")
    evento_id = criar_evento(organizador_a, nome=nome, lotacao=2)
    publicar(organizador_a, evento_id)
    _emitir_ingresso(banco, evento_id, status="pending")
    _emitir_ingresso(banco, evento_id, status="confirmed")

    menor = organizador_a.post(
        f"/organizador/eventos/{evento_id}/editar",
        data={"nome": nome, "inicio": inicio_padrao(), "local": "Bar", "lotacao": "1", "preco": "100.00"},
    )
    assert menor.status_code == 400
    assert banco.um("select lotacao from eventos where id = %s", (evento_id,))["lotacao"] == 2

    maior = organizador_a.post(
        f"/organizador/eventos/{evento_id}/editar",
        data={"nome": nome, "inicio": inicio_padrao(), "local": "Bar", "lotacao": "3", "preco": "100.00"},
    )
    assert maior.status_code == 303
    assert banco.um("select lotacao from eventos where id = %s", (evento_id,))["lotacao"] == 3


@pytest.mark.integra
def test_f1_c7_pagina_de_gestao_tem_url_propria_com_os_blocos(organizador_a) -> None:
    nome = _nome("Gestao")
    evento_id = criar_evento(organizador_a, nome=nome)
    resposta = organizador_a.get(f"/organizador/eventos/{evento_id}")
    assert resposta.status_code == 200
    # a URL própria é o endereço da página e ela hospeda os blocos de gestão (R04)
    assert f"/organizador/eventos/{evento_id}" in resposta.text
    assert "Editar evento" in resposta.text
    assert "Publicar" in resposta.text


@pytest.mark.integra
def test_x01_gestao_exige_sessao_e_nao_vaza_o_nome(base_url, organizador_a) -> None:
    nome = _nome("X01")
    evento_id = criar_evento(organizador_a, nome=nome)

    with httpx.Client(base_url=base_url, follow_redirects=False, timeout=30.0) as anonimo:
        deslogado = anonimo.get(f"/organizador/eventos/{evento_id}")
    assert deslogado.status_code in (303, 401, 403)
    assert nome not in deslogado.text

    logado = organizador_a.get(f"/organizador/eventos/{evento_id}")
    assert logado.status_code == 200
    assert 'name="nome"' in logado.text


@pytest.mark.integra
def test_f1_c4_publicado_aparece_na_api_de_parceiros(organizador_a, api) -> None:
    nome = _nome("API")
    evento_id = criar_evento(organizador_a, nome=nome, lotacao=5, preco="100.00")
    assert publicar(organizador_a, evento_id).status_code == 303
    resposta = api.get("/api/partner/events")
    assert resposta.status_code == 200
    assert any(evento["name"] == nome for evento in resposta.json())
