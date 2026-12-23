"""F2 — Contas, sessão e escopo de acesso (R13).

Tudo contra o produto de verdade, pela rede do compose (HTTP + banco), como manda o
AGENTS.md — nada de mock.

Testes SEM marca (rodam na onda 1, dependem só de F2 e do comportamento atual do
alicerce): cadastro de participante, e-mail único, senha errada, sessão persistida,
logout, e as recusas que não precisam de rota de outra feature (visitante -> login) e
a propriedade de segurança que já vale (a recusa NÃO vaza dado de evento).

Testes `@pytest.mark.integra` (só passam com a onda inteira na main, ou com a correção
do alicerce) — ver a nota no fim do arquivo:

* F2-C1 "ver Meus ingressos", X03 -> F4 (rota e página de "Meus ingressos"; aqui a
  rota existe, mas o esqueleto ainda responde "não implementado").
* F2-C3, X01 -> F1 (`eventos.servico.carregar_evento`).
* X10 -> F6. * X14 -> F7. * X18 -> F8.
* As asserções de STATUS `403`/`404` DEPENDIAM de uma correção de ALICERCE em `main.py`; ela veio
  (o `web.pagina` passou a receber o status do erro) e as asserções passam — ver "Nota de alicerce",
  no fim do arquivo.

Para os testes de escopo, o cenário "evento do organizador A" é montado inserindo a
linha da tabela `eventos` direto no banco (fixture `banco`), de propósito: assim o
teste de F2 não depende de F1 nem do formulário de evento de F1.
"""

from __future__ import annotations

import uuid

import httpx
import pytest

from apoio import ORGANIZADOR_A, ORGANIZADOR_B, PARTICIPANTE, entrar

# ------------------------------------------------------------------ atalhos

SENHA_NOVA = "trocar123"


def email_unico() -> str:
    return f"ana+{uuid.uuid4().hex[:10]}@example.com"


def criar_conta(
    http: httpx.Client,
    *,
    nome: str = "Ana",
    email: str | None = None,
    senha: str = SENHA_NOVA,
    **extras: str,
) -> httpx.Response:
    return http.post(
        "/criar-conta",
        data={"nome": nome, "email": email if email is not None else email_unico(), "senha": senha, **extras},
    )


def semear_evento(
    banco,
    *,
    organizador_id: str = "usr_organizador_a",
    nome: str = "Samba Secreto",
    status: str = "published",
) -> str:
    """Insere um evento direto no banco e devolve o id (sem depender de F1)."""
    evento_id = "evt_" + uuid.uuid4().hex[:6]
    banco.executar(
        """
        insert into eventos (id, organizador_id, nome, inicio, local, lotacao, preco_centavos, status)
        values (%s, %s, %s, now() + interval '30 days', %s, %s, %s, %s)
        """,
        (evento_id, organizador_id, nome, "Bar do Zé", 10, 10000, status),
    )
    return evento_id


def cliente(base_url: str) -> httpx.Client:
    return httpx.Client(base_url=base_url, follow_redirects=False, timeout=30.0)


def cookie_de_sessao(http: httpx.Client) -> str | None:
    return http.cookies.get("catraca_sessao")


# ------------------------------------------------------- F2-C1 cadastro (brief)


def test_f2_c1_visitante_cria_conta_de_participante_e_entra(http: httpx.Client, banco) -> None:
    """Cadastro de participante: 303, papel `participante` e sessão já iniciada."""
    email = email_unico()
    resposta = criar_conta(http, nome="Ana", email=email)

    assert resposta.status_code == 303, resposta.text[:300]
    assert resposta.headers["location"].startswith("/meus-ingressos")

    linha = banco.um("select id, papel from usuarios where lower(email) = lower(%s)", (email,))
    assert linha["papel"] == "participante", "o produto só cria conta de participante"

    token = cookie_de_sessao(http)
    assert token, "criar conta tem de deixar o usuário logado (cookie de sessão)"
    sessao = banco.um("select usuario_id from sessoes where token = %s", (token,))
    assert sessao["usuario_id"] == linha["id"]


def test_f2_c1_a_sessao_reconhece_o_usuario_na_proxima_requisicao(http: httpx.Client) -> None:
    """A sessão persiste entre requisições: a página seguinte já mostra o usuário."""
    criar_conta(http, nome="Ana Clara", email=email_unico())

    pagina = http.get("/entrar")
    assert pagina.status_code == 200
    assert "Ana Clara" in pagina.text, "a sessão tem de identificar o usuário logado"
    assert 'action="/sair"' in pagina.text, "logado -> a página oferece Sair"


@pytest.mark.integra
def test_f2_c1_o_participante_passa_a_ver_meus_ingressos(http: httpx.Client) -> None:
    """F2-C1, parte de "ver Meus ingressos": depende de F4 (onda 2).

    A rota `/meus-ingressos` é de F4; no esqueleto da onda 1 ela ainda responde "não
    implementado", então este item só é verificável com F4 na main.
    """
    criar_conta(http, nome="Ana", email=email_unico())

    pagina = http.get("/meus-ingressos")
    assert pagina.status_code == 200
    assert "Meus ingressos" in pagina.text
    assert "não implementado" not in pagina.text.lower()


# ------------------------------------------------- F2-C2 e-mail único e senha (brief)


def test_f2_c2_email_repetido_e_recusado_com_400(http: httpx.Client, banco) -> None:
    email = email_unico()
    assert criar_conta(http, nome="Ana", email=email).status_code == 303

    segunda = criar_conta(http, nome="Outra", email=email, senha="x1234567")

    assert segunda.status_code == 400, "e-mail em uso tem de voltar ao formulário com 400"
    assert "cadastrad" in segunda.text.lower(), "a mensagem de recusa aparece na página"
    quantos = banco.um("select count(*) as n from usuarios where lower(email) = lower(%s)", (email,))
    assert quantos["n"] == 1, "nada novo é gravado com e-mail repetido"


@pytest.mark.parametrize(
    "mau_email",
    ["sem-arroba", "sem@ponto", "duas@arrobas@x.com", "@semlocal.com", "local@", "", "com espaço@x.com"],
)
def test_f2_c2_email_malformado_e_recusado(http: httpx.Client, mau_email: str) -> None:
    resposta = criar_conta(http, email=mau_email)
    assert resposta.status_code == 400, f"{mau_email!r} deveria ser recusado"
    assert "e-mail válido" in resposta.text.lower()


def test_f2_c2_senha_errada_nao_autentica(http: httpx.Client) -> None:
    resposta = http.post("/entrar", data={"email": PARTICIPANTE[0], "senha": "errada"})

    assert resposta.status_code == 200, "senha errada re-renderiza o formulário"
    assert cookie_de_sessao(http) is None, "senha errada não cria sessão"
    assert "incorret" in resposta.text.lower()


def test_f2_c2_email_inexistente_nao_autentica(http: httpx.Client) -> None:
    resposta = http.post("/entrar", data={"email": "ninguem@example.com", "senha": SENHA_NOVA})
    assert resposta.status_code == 200
    assert cookie_de_sessao(http) is None


# ------------------------------------------- F2-C4 escopo por papel (R13)


def test_f2_c4_visitante_nao_acessa_area_do_organizador(http: httpx.Client, banco) -> None:
    """Visitante (sem sessão) é levado ao login, sem dado de evento vazar."""
    evento = semear_evento(banco, nome="Jazz no Porão")

    for caminho in ("/organizador/eventos", f"/organizador/eventos/{evento}"):
        resposta = http.get(caminho)
        assert resposta.status_code == 303, caminho
        assert resposta.headers["location"].startswith("/entrar"), caminho
        assert "Jazz no Porão" not in resposta.text, caminho


def test_f2_c4_participante_recusado_sem_vazar_dado_do_evento(participante: httpx.Client, banco) -> None:
    """Participante autenticado na área de organizador: a recusa não vaza o evento.

    A recusa acontece ANTES de qualquer leitura do evento (a guarda decide o papel
    primeiro), então o nome do evento não aparece no corpo — é a garantia de R13 que
    vale hoje. A asserção do status HTTP exato (403) está no teste `integra` abaixo.
    """
    evento = semear_evento(banco, nome="Jazz no Porão")

    resposta = participante.get(f"/organizador/eventos/{evento}")
    assert "Jazz no Porão" not in resposta.text, "a recusa não pode vazar dado do evento"
    assert resposta.status_code != 500


def test_f2_c5_nao_existe_rota_de_cadastro_de_organizador(http: httpx.Client) -> None:
    assert http.get("/cadastro-organizador").status_code == 404


def test_f2_c5_papel_do_formulario_e_ignorado(http: httpx.Client, banco) -> None:
    """Mesmo enviando `papel=organizador`, a conta nasce participante."""
    email = email_unico()
    resposta = criar_conta(http, nome="X", email=email, senha="x1234567", papel="organizador")

    assert resposta.status_code == 303
    papel = banco.um("select papel from usuarios where lower(email) = lower(%s)", (email,))["papel"]
    assert papel == "participante"


# ------------------------------------------------------ sessão: persistência e saída


def test_f2_sair_encerra_a_sessao(participante: httpx.Client, banco) -> None:
    token = cookie_de_sessao(participante)
    assert token

    resposta = participante.post("/sair")
    assert resposta.status_code == 303
    assert cookie_de_sessao(participante) is None, "o cookie é limpo no logout"
    assert banco("select 1 from sessoes where token = %s", (token,)) == [], "a linha da sessão some"

    # Sem sessão, a área de organizador manda para o login (prova que a sessão morreu,
    # usando só a guarda de F2 — não depende de F4).
    depois = participante.get("/organizador/eventos")
    assert depois.status_code == 303 and depois.headers["location"].startswith("/entrar")


def test_f2_sessao_apagada_no_banco_deixa_de_autenticar(http: httpx.Client, banco) -> None:
    """Sessão apagada (usuário saiu noutro navegador) não autentica mais."""
    criar_conta(http, nome="Ana", email=email_unico())
    token = cookie_de_sessao(http)
    assert token

    banco.executar("delete from sessoes where token = %s", (token,))

    assert http.get("/organizador/eventos").status_code == 303


# ------------------------------------------------ F2-C3 (depende de F1) e status HTTP


@pytest.mark.integra
def test_f2_c3_organizador_so_ve_os_eventos_dele_pela_url_direta(base_url: str, banco) -> None:
    """F2-C3 (R13): dono vê o evento; outro organizador recebe 404 sem o nome.

    Depende de F1 (`carregar_evento`) e da correção de alicerce do status 404.
    """
    evento = semear_evento(banco, organizador_id="usr_organizador_a", nome="Jazz no Porão")

    with cliente(base_url) as dono, cliente(base_url) as outro:
        entrar(dono, *ORGANIZADOR_A)
        entrar(outro, *ORGANIZADOR_B)

        dele = dono.get(f"/organizador/eventos/{evento}")
        assert dele.status_code == 200
        assert "Jazz no Porão" in dele.text

        alheio = outro.get(f"/organizador/eventos/{evento}")
        assert alheio.status_code == 404, "evento de outro organizador é 404, não 403"
        assert "Jazz no Porão" not in alheio.text


@pytest.mark.integra
def test_f2_c4_participante_recebe_403(participante: httpx.Client, banco) -> None:
    """O status exato da recusa: participante em área de organizador recebe 403.

    Depende da correção de ALICERCE em `main.py` (hoje o tratador devolve a página 403
    com status 200). O corpo já não vaza nada (teste sem marca acima).
    """
    evento = semear_evento(banco, nome="Jazz no Porão")
    resposta = participante.get(f"/organizador/eventos/{evento}")
    assert resposta.status_code == 403
    assert "Jazz no Porão" not in resposta.text


@pytest.mark.integra
def test_f2_c4_organizador_nao_entra_na_area_do_participante(organizador_a: httpx.Client) -> None:
    """O outro lado da porta: `exigir_participante` recusa organizador (403).

    Depende de F4 (a rota `/meus-ingressos` ainda é esqueleto) e da correção do status
    em `main.py`.
    """
    resposta = organizador_a.get("/meus-ingressos")
    assert resposta.status_code == 403


@pytest.mark.integra
def test_f2_c4_visitante_no_meus_ingressos_vai_para_o_login(http: httpx.Client) -> None:
    """`exigir_participante` manda o visitante ao login. Depende de F4."""
    resposta = http.get("/meus-ingressos")
    assert resposta.status_code == 303
    assert resposta.headers["location"].startswith("/entrar")


# ------------------------------------------------- cross-feature (dependentes de outras)


@pytest.mark.integra
def test_x01_gestao_do_dono_mostra_o_formulario_e_o_visitante_nao(base_url: str, banco) -> None:
    """X01 (E01 F2→F1): logado como dono, a gestão responde o formulário de edição;
    deslogado, a mesma URL não devolve o formulário nem o nome do evento. Depende de F1.
    """
    evento = semear_evento(banco, organizador_id="usr_organizador_a", nome="Jazz no Porão")

    with cliente(base_url) as dono:
        entrar(dono, *ORGANIZADOR_A)
        pagina = dono.get(f"/organizador/eventos/{evento}")
        assert pagina.status_code == 200
        assert 'name="nome"' in pagina.text, "a gestão do dono tem o formulário de edição"

    with cliente(base_url) as visitante:
        anonima = visitante.get(f"/organizador/eventos/{evento}")
        assert anonima.status_code == 303
        assert "Jazz no Porão" not in anonima.text
        assert 'name="nome"' not in anonima.text


@pytest.mark.integra
def test_x03_ingresso_aparece_so_para_o_comprador(base_url: str, banco) -> None:
    """X03 (E03 F2→F4): o ingresso aparece em "Meus ingressos" de quem comprou (R09).

    Depende de F1 (evento), F4 (compra e listagem) e F3 (cobrança) — onda 2.

    Hermético: olha só para o ingresso que ESTE teste criou (o `codigo`), nunca para o
    estado geral. A participante da seed pode já ter ingressos de uma avaliação manual, e
    um nome de evento fixo ("Jazz no Porão") não distingue o nosso ingresso do dela — por
    isso o evento leva um nome único e a asserção do outro lado é sobre o `codigo` criado.
    """
    nome = "Jazz no Porão " + uuid.uuid4().hex[:8]
    evento = semear_evento(banco, organizador_id="usr_organizador_a", nome=nome)

    with cliente(base_url) as comprador, cliente(base_url) as outro:
        assert criar_conta(comprador, nome="Ana", email=email_unico()).status_code == 303
        compra = comprador.post(f"/eventos/{evento}/compras", data={"cartao": "4000000000000001"})
        assert compra.status_code in (200, 303), compra.text[:300]

        # o código do ingresso que ESTE teste acabou de criar (o evento é novo e só tem ele)
        codigo = banco.um(
            "select codigo from ingressos where evento_id = %s", (evento,)
        )["codigo"]

        minha = comprador.get("/meus-ingressos")
        assert codigo in minha.text, "o comprador vê o código do ingresso que criou"
        assert nome in minha.text, "o comprador vê o próprio evento"

        entrar(outro, *PARTICIPANTE)
        pagina_do_outro = outro.get("/meus-ingressos").text
        assert codigo not in pagina_do_outro, "o ingresso do comprador não vaza para outro"
        assert nome not in pagina_do_outro, "o evento do comprador não vaza para outro"


@pytest.mark.integra
def test_x10_organizador_b_nao_faz_check_in_no_evento_de_a(base_url: str, banco) -> None:
    """X10 (E10 F2→F6): B recebe recusa e o check-in de A não é gravado. Depende de F6."""
    evento = semear_evento(banco, organizador_id="usr_organizador_a")
    ingresso_id = "tkt_" + uuid.uuid4().hex[:6]
    codigo = uuid.uuid4().hex[:8].upper()
    banco.executar(
        "insert into ingressos (id, codigo, evento_id, status, canal, preco_centavos)"
        " values (%s, %s, %s, 'confirmed', 'web', 10000)",
        (ingresso_id, codigo, evento),
    )

    with cliente(base_url) as b:
        entrar(b, *ORGANIZADOR_B)
        resposta = b.post(f"/organizador/eventos/{evento}/check-in", data={"codigo": codigo})
        assert resposta.status_code in (403, 404)

    assert banco.um("select check_in_em from ingressos where id = %s", (ingresso_id,))["check_in_em"] is None


@pytest.mark.integra
def test_x14_organizador_b_nao_cancela_o_evento_de_a(base_url: str, banco) -> None:
    """X14 (E14 F2→F7): B recebe recusa e o evento de A segue publicado. Depende de F7."""
    evento = semear_evento(banco, organizador_id="usr_organizador_a", status="published")

    with cliente(base_url) as b:
        entrar(b, *ORGANIZADOR_B)
        resposta = b.post(f"/organizador/eventos/{evento}/cancelar")
        assert resposta.status_code in (403, 404)

    assert banco.um("select status from eventos where id = %s", (evento,))["status"] == "published"


@pytest.mark.integra
def test_x18_organizador_b_nao_ve_o_painel_de_a(base_url: str, banco) -> None:
    """X18 (E18 F2→F8): B não obtém número do painel de A, nem pela URL direta.

    Depende de F1 (página), F8 (painel) e da correção do status 404 em `main.py`.
    """
    evento = semear_evento(banco, organizador_id="usr_organizador_a")

    with cliente(base_url) as b:
        entrar(b, *ORGANIZADOR_B)
        resposta = b.get(f"/organizador/eventos/{evento}")
        assert resposta.status_code == 404
        corpo = resposta.text.lower()
        assert "confirmados" not in corpo and "receita" not in corpo


# -----------------------------------------------------------------------------
# Nota de alicerce — RESOLVIDA (fica como registro de quem era a correção)
#
# Esta nota registrava um defeito do ALICERCE, não de F2: `main.py` (congelado) tratava
# `AcessoNegado` e `NaoEncontrado` com `web.pagina(request, "403.html"/"404.html", ...)`, mas
# `web.pagina` não recebia `status_code`, e a recusa saía com 200:
#
#     curl -s -b <cookie do participante> $WEB/organizador/eventos/<id> -o /dev/null -w '%{http_code}'
#     # 200  (o contrato F2-C4 espera 403)
#
# O alicerce corrigiu (`web.pagina` passou a receber o status do erro), e as asserções de 403/404
# desta suíte passam. F2 nunca tocou em `main.py`. A nota fica porque o defeito existiu e porque
# explicita que a correção não era desta feature.
