"""F4 — Vagas, compra na vitrine e Meus ingressos (F4-C1..F4-C6, X02..X16).

Tudo contra o produto de verdade, pela rede do compose (HTTP + banco), como manda o
AGENTS.md — nada de mock. A rajada de R07 (F4-C4) mora no arquivo próprio,
`test_concorrencia.py`.

Os itens que só fecham com a onda 3/4 (F5/F6/F7/F8) vêm marcados `integra` e pulam
sozinhos enquanto a dependência não estiver na main — assim não viram falha nova.
"""

from __future__ import annotations

import importlib
import sys
import types
import uuid
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from apoio import (
    CARTAO_APROVA_LENTO,
    CARTAO_APROVA_RAPIDO,
    CARTAO_RECUSA_LENTO,
    ORGANIZADOR_A,
    PARTICIPANTE,
    criar_conta,
    criar_e_publicar,
    editar,
    entrar,
    esperar,
)

# ------------------------------------------------------------------ utilidades


def cliente(base_url: str) -> httpx.Client:
    return httpx.Client(base_url=base_url, follow_redirects=False, timeout=30.0)


def _nome(prefixo: str) -> str:
    return f"{prefixo} {uuid.uuid4().hex[:6]}"


def _ocupadas(banco, evento_id: str) -> int:
    return banco.um(
        "select count(*) as n from ingressos"
        " where evento_id = %s and status in ('pending', 'confirmed')",
        (evento_id,),
    )["n"]


def _callback(base_url: str, referencia: str, resultado: str) -> httpx.Response:
    """Aplica o veredito do gateway direto no produto (rota interna de F3)."""
    return httpx.post(
        f"{base_url}/internos/pagamentos/callback",
        json={"referencia": referencia, "resultado": resultado},
        timeout=10.0,
    )


def _ou_pular(resposta: httpx.Response, esperados: tuple[int, ...], dependencia: str) -> None:
    if resposta.status_code not in esperados:
        pytest.skip(f"depende de {dependencia}: HTTP {resposta.status_code}")


def _mensagem_do_check_in(resposta: httpx.Response) -> str:
    """A mensagem de R10 que o redirect do check-in entrega, já decodificada.

    O cabeçalho `Location` é uma URI: o `RedirectResponse` do Starlette sempre
    percent-encoda o valor, então o espaço do texto humano chega como `+` (ou `%20`) e o
    acento como `%C3%A1`. Assertar o texto contra o cabeçalho cru é assertar contra o
    encoding — e nenhuma URI válida tem espaço literal. O que interessa é a mensagem que
    a página mostra, então é ela que se compara aqui.
    """
    destino = resposta.headers.get("location", "")
    valores = parse_qs(urlsplit(destino).query).get("checkin", [""])
    return valores[0]


# ------------------------------------- inventário puro (import sem puxar a web toda)
# Mesmo artifício de `test_f3_pagamentos.py`: carrega o módulo REAL do produto sem
# importar a árvore de features (que precisa de FastAPI montado). Aqui ele serve para
# provar `vagas_disponiveis` sem depender de nenhuma rota.

_RAIZ_DO_APP = "/srv/app"


def _carregar_inventario():
    if _RAIZ_DO_APP not in sys.path:
        sys.path.insert(0, _RAIZ_DO_APP)
    import catraca  # noqa: F401

    for pacote in ("catraca.features", "catraca.features.compra"):
        if pacote not in sys.modules:
            casquinha = types.ModuleType(pacote)
            casquinha.__path__ = [f"{_RAIZ_DO_APP}/{pacote.replace('.', '/')}"]
            sys.modules[pacote] = casquinha
    return importlib.import_module("catraca.features.compra.inventario")


inventario = _carregar_inventario()


# ---------------------------------------------------------- F4-C1 (R05, R06, R09)


def test_f4_c1_compra_nasce_pending_ocupa_vaga_e_aparece_em_meus_ingressos(base_url: str, banco) -> None:
    nome = _nome("Jazz F4C1")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=2, preco="100,00")
        entrar(participante, *PARTICIPANTE)

        # cartão 0003: aprova devagar, então o ingresso fica `pending` durante o teste.
        compra = participante.post(f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO})
        assert compra.status_code == 303
        assert compra.headers["location"].startswith("/meus-ingressos")

        linha = banco.um(
            "select id, codigo, status, preco_centavos, canal, comprador_usuario_id"
            "  from ingressos where evento_id = %s",
            (evento,),
        )
        assert linha["status"] == "pending"
        assert len(linha["codigo"]) == 8, "o código tem 8 caracteres (R09)"
        assert linha["preco_centavos"] == 10000
        assert linha["canal"] == "web"
        assert linha["comprador_usuario_id"] is not None
        assert _ocupadas(banco, evento) == 1, "o pendente ocupa vaga (R05)"

        pagina = participante.get("/meus-ingressos")
        assert pagina.status_code == 200
        assert nome in pagina.text
        assert linha["codigo"] in pagina.text
        assert "Pendente" in pagina.text


# ------------------------------------------------------------- F4-C2 (R05, R06, R08)


def test_f4_c2_pendente_ocupa_recusa_libera_aprovacao_mantem(base_url: str, banco) -> None:
    nome = _nome("Vaga F4C2")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=1, preco="10,00")
        entrar(participante, *PARTICIPANTE)

        # 1) compra pendente ocupa a única vaga
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_RECUSA_LENTO}
        ).status_code == 303
        primeiro = banco.um(
            "select id, referencia_pagamento from ingressos where evento_id = %s", (evento,)
        )
        assert _ocupadas(banco, evento) == 1

        # sem vaga, a segunda tentativa é recusada (a vitrine volta com 409)
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 409

        # 2) o gateway RECUSA -> a vaga é liberada (declined não conta)
        assert _callback(base_url, primeiro["referencia_pagamento"], "declined").status_code == 200
        assert banco.um("select status from ingressos where id = %s", (primeiro["id"],))["status"] == "declined"
        assert _ocupadas(banco, evento) == 0, "a recusa libera a vaga (R08)"

        # 3) a vaga livre aceita nova compra; o gateway APROVA -> a vaga é mantida
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
        ).status_code == 303
        segundo = banco.um(
            "select id, referencia_pagamento from ingressos"
            "  where evento_id = %s and status = 'pending'",
            (evento,),
        )
        assert _ocupadas(banco, evento) == 1
        assert _callback(base_url, segundo["referencia_pagamento"], "approved").status_code == 200
        assert banco.um("select status from ingressos where id = %s", (segundo["id"],))["status"] == "confirmed"
        assert _ocupadas(banco, evento) == 1, "a aprovação mantém a vaga (R08)"


# --------------------------------------------------------------------- F4-C3 (R07)


def test_f4_c3_evento_lotado_exibe_ingressos_esgotados(base_url: str, banco) -> None:
    nome = _nome("Ultima Vaga")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=1, preco="10,00")
        entrar(participante, *PARTICIPANTE)

        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 303

        vitrine = httpx.get(f"{base_url}/", timeout=10.0)
        assert "Ingressos esgotados" in vitrine.text, "a vitrine traz o rótulo de R07"

        # a tentativa de compra é recusada com 409 e nada é gravado
        recusa = participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        )
        assert recusa.status_code == 409
        assert "Ingressos esgotados" in recusa.text
        assert banco.um(
            "select count(*) as n from ingressos where evento_id = %s", (evento,)
        )["n"] == 1


# ------------------------------------------------------------- F4-C5 (R05, R11)


def test_f4_c5_vagas_disponiveis_e_zero_em_evento_cancelado() -> None:
    """A derivação pura de R05: evento cancelado tem 0 vagas (não há branch de cancel.)."""
    cancelado = inventario.Evento(
        id="evt_cancelado",
        organizador_id="usr_x",
        nome="Vai ser cancelado",
        inicio=None,  # type: ignore[arg-type]
        local="Bar",
        lotacao=10,
        preco_centavos=1000,
        status="cancelled",
    )
    assert inventario.vagas_disponiveis(None, cancelado) == 0


def test_f4_c5_evento_cancelado_nao_vende(base_url: str, banco) -> None:
    nome = _nome("Cancelado F4C5")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="10,00")
        entrar(participante, *PARTICIPANTE)

        # F7 (cancelamento) ainda não está na main: aplicamos o efeito direto no banco.
        banco.executar(
            "update eventos set status = 'cancelled', cancelado_em = now() where id = %s",
            (evento,),
        )

        recusa = participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        )
        assert recusa.status_code == 404, "cancelado não vende (event_not_available)"
        assert banco.um(
            "select count(*) as n from ingressos where evento_id = %s", (evento,)
        )["n"] == 0, "nada é gravado num evento cancelado"


# --------------------------------------------------------------------- F4-C6 (R03)


def test_f4_c6_preco_do_ingresso_e_o_vigente_na_compra(base_url: str, banco) -> None:
    nome = _nome("Preco Vigente")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")
        entrar(participante, *PARTICIPANTE)

        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 303

        # muda o preço do evento: NÃO pode reescrever o ingresso já emitido.
        resposta = editar(organizador, evento, nome=nome, lotacao=5, preco="150,00")
        assert resposta.status_code == 303, resposta.text[:200]

        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 303

        precos = [
            linha["preco_centavos"]
            for linha in banco(
                "select preco_centavos from ingressos where evento_id = %s order by criado_em",
                (evento,),
            )
        ]
        assert precos == [10000, 15000], f"preço vigente por compra: {precos}"


# ------------------------------------------------------------------ validação de cartão


def test_cartao_fora_de_16_digitos_e_recusado_antes_de_criar_ingresso(base_url: str, banco) -> None:
    nome = _nome("Cartao Ruim")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="10,00")
        entrar(participante, *PARTICIPANTE)

        for invalido in ("123", "400000000000000", "4000 0000 0000 0001", "aaaa"):
            resposta = participante.post(
                f"/eventos/{evento}/compras", data={"cartao": invalido}
            )
            assert resposta.status_code == 400, invalido
            assert "Cartão inválido" in resposta.text, invalido

        assert banco.um(
            "select count(*) as n from ingressos where evento_id = %s", (evento,)
        )["n"] == 0, "cartão inválido não cria ingresso (F3-C8)"


# --------------------------------------------------------- X02 (E02 F1->F4: preço)


def test_x02_publicar_torna_comprável_com_o_preco_cadastrado(base_url: str, banco) -> None:
    nome = _nome("Jazz X02")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=2, preco="100,00")
        entrar(participante, *PARTICIPANTE)

        vitrine = httpx.get(f"{base_url}/", timeout=10.0)
        assert nome in vitrine.text, "o evento publicado aparece na vitrine"

        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 303
        preco = banco.um(
            "select preco_centavos from ingressos where evento_id = %s", (evento,)
        )["preco_centavos"]
        assert preco == 10000, "a primeira compra grava o preço cadastrado (R03)"


# ------------------------------------------------ X03 (E03 F2->F4: lista do comprador)


def test_x03_ingresso_aparece_so_para_o_comprador(base_url: str) -> None:
    nome = _nome("Jazz X03")
    with (
        cliente(base_url) as organizador,
        cliente(base_url) as comprador,
        cliente(base_url) as outro,
    ):
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=3, preco="10,00")

        email = f"comprador-{uuid.uuid4().hex[:8]}@example.com"
        assert criar_conta(comprador, "Comprador X03", email, "senha12345").status_code == 303
        assert comprador.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 303
        assert nome in comprador.get("/meus-ingressos").text

        entrar(outro, *PARTICIPANTE)
        assert nome not in outro.get("/meus-ingressos").text, "não vaza a lista do outro"


# ------------------------------------------- X04 (E04 F4->F3: gateway acionado)


def test_x04_gateway_recebe_a_solicitacao_logo_apos_a_compra(base_url: str, banco) -> None:
    nome = _nome("Jazz X04")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="10,00")
        entrar(participante, *PARTICIPANTE)

        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_LENTO}
        ).status_code == 303
        linha = banco.um(
            "select status, referencia_pagamento from ingressos where evento_id = %s",
            (evento,),
        )
        assert linha["status"] == "pending"
        assert linha["referencia_pagamento"], "a referência existe: a cobrança foi pedida (E04)"


# --------------------------------------------- X05 (E05 F3->F4: aprovação confirma)


def test_x05_aprovado_sai_de_pending_para_confirmed(base_url: str, banco) -> None:
    nome = _nome("Jazz X05")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")
        entrar(participante, *PARTICIPANTE)

        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
        ).status_code == 303

        def confirmou() -> bool:
            return (
                banco.um("select status from ingressos where evento_id = %s", (evento,))["status"]
                == "confirmed"
            )

        # A espera é folgada de propósito: quem mede o teto do critério é o delta do
        # banco, logo abaixo, que não tem a latência da sondagem.
        esperar(confirmou, limite=15.0)

        # X05: da criação do ingresso (a compra) até a resposta do gateway ser
        # registrada — `criado_em` e `resposta_do_gateway_em` são `now()` do mesmo
        # relógio (o do banco), então o delta é a latência real.
        linha = banco.um(
            "select status, criado_em, resposta_do_gateway_em"
            "  from ingressos where evento_id = %s",
            (evento,),
        )
        assert linha["status"] == "confirmed"
        latencia = (linha["resposta_do_gateway_em"] - linha["criado_em"]).total_seconds()
        assert latencia <= 5.0, (
            f"X05: o ingresso confirmou em {latencia * 1000:.0f} ms,"
            " acima dos 5 000 ms do critério"
        )
        assert _ocupadas(banco, evento) == 1


# ---------------------------------- X07/X09/X12/X16: só com F5/F6/F7/F8 (integra)


@pytest.mark.integra
def test_x07_compra_pela_api_consome_uma_vaga(base_url: str, api: httpx.Client, banco) -> None:
    nome = _nome("Jazz X07")
    with cliente(base_url) as organizador:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=3, preco="10,00")

    listagem = api.get("/api/partner/events")
    _ou_pular(listagem, (200,), "F5 (API de parceiros)")

    def cadeiras(pagina: list[dict]) -> int:
        return next(item["availableSeats"] for item in pagina if item["id"] == evento)

    antes = cadeiras(listagem.json())
    compra = api.post(
        f"/api/partner/events/{evento}/purchases",
        json={"buyerEmail": "x@example.com", "cardNumber": CARTAO_APROVA_RAPIDO},
    )
    _ou_pular(compra, (202,), "F5 (API de parceiros)")
    depois = cadeiras(api.get("/api/partner/events").json())
    assert depois == antes - 1


@pytest.mark.integra
def test_x09_codigo_de_meus_ingressos_e_o_que_o_checkin_aceita(base_url: str, banco) -> None:
    nome = _nome("Jazz X09")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=3, preco="10,00")
        entrar(participante, *PARTICIPANTE)
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
        ).status_code == 303
        esperar(
            lambda: banco.um("select status from ingressos where evento_id = %s", (evento,))["status"]
            == "confirmed",
            limite=15.0,
        )
        codigo = banco.um("select codigo from ingressos where evento_id = %s", (evento,))["codigo"]

        resposta = organizador.post(
            f"/organizador/eventos/{evento}/check-in", data={"codigo": codigo}
        )
        _ou_pular(resposta, (303,), "F6 (check-in)")
        assert _mensagem_do_check_in(resposta) == "Entrada liberada"

        outro = criar_e_publicar(organizador, nome=_nome("Outro X09"), lotacao=3, preco="10,00")
        recusa = organizador.post(
            f"/organizador/eventos/{outro}/check-in", data={"codigo": codigo}
        )
        _ou_pular(recusa, (303,), "F6 (check-in)")
        assert _mensagem_do_check_in(recusa) == "Ingresso inválido para este evento"


@pytest.mark.integra
def test_x12_cancelamento_transiciona_os_ingressos_de_f4(base_url: str, banco) -> None:
    nome = _nome("Jazz X12")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="10,00")
        entrar(participante, *PARTICIPANTE)

        # confirmado (0001 rápido)
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
        ).status_code == 303
        esperar(
            lambda: banco.um(
                "select count(*) as n from ingressos where evento_id = %s and status = 'confirmed'",
                (evento,),
            )["n"]
            == 1,
            limite=15.0,
        )
        # pendente (0004 lento)
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_RECUSA_LENTO}
        ).status_code == 303

        cancelar = organizador.post(f"/organizador/eventos/{evento}/cancelar")
        _ou_pular(cancelar, (303,), "F7 (cancelamento)")
        esperar(
            lambda: banco.um(
                "select count(*) as n from ingressos"
                " where evento_id = %s and status in ('refunded', 'cancelled')",
                (evento,),
            )["n"]
            == 2,
            limite=15.0,
        )
        estados = {
            linha["status"]
            for linha in banco("select status from ingressos where evento_id = %s", (evento,))
        }
        assert estados == {"refunded", "cancelled"}, estados


@pytest.mark.integra
def test_x16_painel_soma_confirmados_e_receita_por_preco_de_compra(
    base_url: str, banco
) -> None:
    nome = _nome("Jazz X16")
    with cliente(base_url) as organizador, cliente(base_url) as participante:
        entrar(organizador, *ORGANIZADOR_A)
        evento = criar_e_publicar(organizador, nome=nome, lotacao=5, preco="100,00")

        pagina = organizador.get(f"/organizador/eventos/{evento}")
        if "Confirmados" not in pagina.text:
            pytest.skip("depende de F8 (painel)")

        entrar(participante, *PARTICIPANTE)
        for _ in range(2):
            assert participante.post(
                f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
            ).status_code == 303
        editar(organizador, evento, nome=nome, lotacao=5, preco="150,00")
        assert participante.post(
            f"/eventos/{evento}/compras", data={"cartao": CARTAO_APROVA_RAPIDO}
        ).status_code == 303
        esperar(
            lambda: banco.um(
                "select count(*) as n from ingressos where evento_id = %s and status = 'confirmed'",
                (evento,),
            )["n"]
            == 3,
            limite=15.0,
        )

        painel = organizador.get(f"/organizador/eventos/{evento}").text
        assert 'data-painel="confirmados">3<' in painel
        assert "R$ 350,00" in painel
