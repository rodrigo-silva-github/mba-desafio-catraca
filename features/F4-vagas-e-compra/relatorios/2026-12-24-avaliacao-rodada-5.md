# Relatório de avaliação — F4 (Vagas, compra na vitrine e Meus ingressos) — rodada 5

- **Data:** 2026-12-24 (execução entre 00:0x e 00:3x UTC)
- **Commit avaliado:** `acc793b3ec64efb402036c8ffeadba018fde60c9`
  (`git rev-parse HEAD` executado em `.worktrees/avaliacao-f4-r5`, branch `avaliacao/f4-rodada-5`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash
- **Contrato avaliado:** `features/F4-vagas-e-compra/contrato.md`
- **Spec avaliada:** `features/F4-vagas-e-compra/spec.md`
- **Esta é a rodada 5.** A rodada 4, do commit `47139be`, está no diretório
  (`relatorios/2026-12-24-avaliacao-rodada-4.md`) e **não foi editada**.
- **Ambiente:** worktree `.worktrees/avaliacao-f4-r5`, projeto compose `catraca-av-f4r5`, produto em
  `http://localhost:8120`, gateway em `http://localhost:8220`, banco em `localhost:5520`.
  Onde o contrato usa `$WEB`/`$API`, usei essas portas; a chave de parceiro é a da seed
  (`X-Api-Key: catraca-parceiro-local`, exibida como `***` por algumas ferramentas de leitura —
  ver AGENTS.md §"Como escrever um relatório de avaliação"; não é defeito).

## Resumo

Os **15 itens** do contrato (F4-C1…F4-C6 e X02, X03, X04, X05, X07, X09, X12, X16, X19) foram
executados na ordem. Resultado: **15 aprovados, 0 reprovados — nenhum defeito de feature.**

O **X19 reescrito confere AO PÉ DA LETRA**: o item agora cria, publica e usa o **próprio** evento
(`novo_evento 3 100.00 "Contagem X19"`), deixa uma compra `confirmed` (final `0001`) e uma `pending`
(final `0004`) — as duas ocupando vaga — e obtém `400` na lotação `1` e `303` na `2`, com ocupadas
`2` e lotação final `2`, exatamente como o item cobra. A ressalva de contrato da rodada 4 (o X19
reusava o `$E10` do X05, que tinha lotação 5 e uma só compra) **não se repete**: o item não depende
mais do estado deixado pelo item anterior.

O **X05** foi medido como o item manda — pelo intervalo que o **produto persiste**
(`resposta_do_gateway_em − criado_em`, os dois `now()` do relógio do banco), e não pelo relógio da
sondagem: `2 867 ms ≤ 5 000 ms`, passou na primeira medição (não foi preciso repetir).

Prova de R07 feita com processos concorrentes de verdade: a rajada manual de 30 `curl` simultâneos
deu `5×202` e `25×409` com `5` linhas no banco, e repetiu idêntico num evento novo; o
`test_concorrencia.py` passou (1 teste com 3 rodadas internas). Os gates do projeto passaram:
**lint limpo + 151 passed**.

Contagem: **15 aprovados / 0 reprovados**.

---

## F4-C1 — Compra na vitrine nasce `pending`, ocupa vaga e aparece em "Meus ingressos" — **APROVADO**

```
E1=evt_f6tvjb
http=303 redirect=http://localhost:8120/meus-ingressos?recado=Compra+registrada.+O+pagamento+est%C3%A1+sendo+processado.
     id     |  codigo  | status  | preco_centavos
------------+----------+---------+----------------
 tkt_kdh9yx | 42U7EQUK | pending |          10000
(1 row)

--- meus-ingressos (grep) ---
42U7EQUK
Jazz no Porão
Pendente
```

**Esperado x obtido:** `303` para `/meus-ingressos` (ok); ingresso `pending`, código de 8 caracteres
(`42U7EQUK`), `10000` centavos (ok); "Meus ingressos" mostra o nome do evento, o rótulo `Pendente` e o
mesmo código (ok). (R05, R06, R09)

---

## F4-C2 — Pendente ocupa; recusa libera; aprovação mantém — **APROVADO**

```
E2=evt_6ae2bc
T(recusa)=tkt_vjda2u
status_recusa=declined
-- ocupadas apos recusa (esperado 0) --
 count
-------
     0
(1 row)

T2(aprovacao)=tkt_8dsar9
status_aprovacao=confirmed
-- ocupadas apos aprovacao (esperado 1) --
 count
-------
     1
(1 row)
```

**Esperado x obtido:** após a recusa as vagas ocupadas voltam a `0`; após a aprovação ficam `1`.
(ok) (R05, R06, R08)

---

## F4-C3 — Evento esgotado exibe "Ingressos esgotados" na vitrine — **APROVADO**

```
E3=evt_dedzyk
T=tkt_c28v86
esgotados_count=2
compra_esgotado_http=409
```

**Esperado x obtido:** a vitrine traz `Ingressos esgotados` (contagem `2`, ≥1) e a tentativa de compra
recebe `409`. (ok) (R07)

---

## F4-C4 — 30 compras simultâneas num evento de lotação 5: 5 sucessos e 25 recusas — **APROVADO**

### Parte 1 — a rajada real pela API (30 processos concorrentes), repetida em evento novo

```
E4=evt_csc3ug
      5 202
     25 409
-- ocupadas (esperado 5) --
 count
-------
     5
(1 row)

--- 2a rajada em evento novo (repetição) ---
E4b=evt_9w2jsk
      5 202
     25 409
-- ocupadas (esperado 5) --
 count
-------
     5
(1 row)
```

Exatamente `5×202` e `25×409`; banco com `5` ocupadas; repetição idêntica. **As vagas ocupadas nunca
passaram da lotação.** (R05, R07)

### Parte 2 — `test_concorrencia.py`

```
docker compose --profile testes run --rm testes pytest -q /testes/test_concorrencia.py
.                                                                        [100%]
1 passed in 3.10s
```

(É **1 teste** que faz 3 rodadas internas — `RODADAS = 3` —, cada uma afirmando 5 sucessos, 25 recusas,
5 linhas criadas e 5 vagas ocupadas. Verde.)

---

## F4-C5 — Evento cancelado tem `vagas_disponiveis = 0` — **APROVADO**

```
E5=evt_7pv93e
cancelar_http=303
  status
-----------
 cancelled
(1 row)

-- vagas_disponiveis pela FUNCAO DO PRODUTO (esperado 0) --
0
```

O comando chama a **mesma função do produto** (`vagas_disponiveis` de
`catraca.features.compra.inventario`) em vez de reescrever a conta em SQL, e devolve `0` — e não `5`
(que seria a conta `lotação − ocupadas`). (R05, R11)

---

## F4-C6 — O preço gravado no ingresso é o vigente no momento da compra — **APROVADO**

```
E6=evt_wq5me2
editar_http=303
-- preco_centavos por compra (esperado 10000, 15000) --
 preco_centavos
----------------
          10000
          15000
(2 rows)
```

**Esperado x obtido:** a primeira compra grava `10000` e a segunda `15000`; a mudança de preço não
reescreveu a compra anterior. (ok) (R03)

---

## X02 — E02 F1→F4 (publicar torna comprável com o preço/lotação cadastrados) — **APROVADO**

```
E7=evt_n5g3dp
availableSeats=2
T=tkt_bwyrxk
 preco_centavos
----------------
          10000
(1 row)
```

**Esperado x obtido:** `availableSeats` = lotação (`2`); o preço gravado na primeira compra é o do
cadastro (`10000`). (ok) (R02, R03, R06)

---

## X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" só do comprador) — **APROVADO**

```
E8=evt_wsacr6
compra=http303
part_ve=1
criar_conta=http303
outro_ve=0
```

**Esperado x obtido:** aparece para quem comprou (`1`) e **não** para o outro participante recém-criado
(Zoe, `zoe@example.com`, autenticado de fato — `criar-conta` retornou `303`; ver `outro_ve=0`). (ok)
(R09)

> Nota de execução: o cookie jar `/tmp/catraca-f4-outro.txt` é o mesmo caminho privado do contrato e
> sobrou de execuções anteriores desta máquina; removi-o antes do item para o `criar-conta` rodar limpo.
> Não afeta a avaliação (a conta e a sessão do outro participante são criadas pelo próprio item).

---

## X04 — E04 F4→F3 (gateway recebe a solicitação logo após a compra) — **APROVADO**

```
E9=evt_yjkgvr
T=tkt_x7frus
 status  | referencia_pagamento
---------+----------------------
 pending | cob_c4f6t9zz
(1 row)
```

**Esperado x obtido:** logo após a compra o ingresso está `pending` e `referencia_pagamento` **não é
nulo** (`cob_c4f6t9zz`) — o produto obteve a referência, provando que o gateway foi acionado. (ok) (R06)

---

## X05 — E05 F3→F4 (aprovado vira `confirmed` em até 5 s e conta em Confirmados) — **APROVADO**

Medido como o item agora manda: pelo **intervalo que o produto persiste**
(`resposta_do_gateway_em − criado_em`, os dois `now()` do relógio do banco), não pelo relógio da
sondagem. Rodado **isolado** (nada mais rodando no ambiente no momento):

```
E10=evt_ce7d9w
T=tkt_qru7ky
transicionou para confirmed
-- intervalo persistido pelo PRODUTO (resposta_do_gateway_em - criado_em) em ms (esperado <=5000) --
  ms
------
 2867
(1 row)

-- confirmados (esperado 1) --
 count
-------
     1
(1 row)

-- painel --
<div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">1</dd></div>
```

**Esperado x obtido:** com o final `0001`, o ingresso transicionou `pending → confirmed`; o intervalo
gravado pelo produto foi **2 867 ms ≤ 5 000 ms**; conta em Confirmados (`1`). (ok) (R08, R12).
Passou na **primeira** medição, com ~2,1 s de folga; **não foi preciso repetir** o item.

---

## X07 — E07 F4→F5 (compra pela API consome uma vaga) — **APROVADO**

```
E11=evt_xc2ww8
antes: 3
depois: 2
```

**Esperado x obtido:** a listagem seguinte tem `availableSeats` uma unidade menor (`3 → 2`). (ok)
(R05, R06)

---

## X09 — E09 F4→F6 (o código de "Meus ingressos" é o que o check-in aceita; não vale em outro evento) — **APROVADO**

O contrato deixa a extração do código em aberto (`# extraia o código`); extraí com `grep -Eo '[A-Z0-9]{8}'`
e usei o helper `mensagem_do_checkin` do próprio contrato:

```
E12=evt_26n58d
C=G4JJW2U6
EB=evt_95uwqy
-- check-in no evento dono (esperado: Entrada liberada) --
  location=/organizador/eventos/evt_26n58d?checkin=Entrada+liberada
Entrada liberada
-- check-in do mesmo codigo em outro evento (esperado: Ingresso inválido para este evento) --
  location=/organizador/eventos/evt_95uwqy?checkin=Ingresso+inv%C3%A1lido+para+este+evento
Ingresso inválido para este evento
```

**Esperado x obtido:** o mesmo código exibido em "Meus ingressos" libera a entrada no evento dele
(`Entrada liberada`) e é recusado no check-in de outro evento (`Ingresso inválido para este evento`).
As duas mensagens são lidas na página apontada pelo `Location` do `303` (o corpo é vazio). (ok)
(R09, R10)

---

## X12 — E12 F4→F7 (o cancelamento transiciona exatamente os ingressos que F4 criou) — **APROVADO**

```
E13=evt_2ppbf5
A=tkt_w625kc B=tkt_nzn2k9 D=tkt_umfber
antes_cancelar: A=confirmed B=pending D=declined
cancelar_http=303
tkt_w625kc -> refunded
tkt_nzn2k9 -> cancelled
tkt_umfber -> declined
     id     |  status
------------+-----------
 tkt_umfber | declined
 tkt_w625kc | refunded
 tkt_nzn2k9 | cancelled
(3 rows)
```

**Esperado x obtido:** `confirmed → refunded`, `pending → cancelled`, `declined` **não muda**. (ok)
(R11)

---

## X16 — E16 F4→F8 (Confirmados 3 e Receita R$ 350,00 após três compras confirmadas) — **APROVADO**

```
E14=evt_rydy5e
editar_http=303
-- painel --
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00</dd></div>
-- ingressos --
  status   | preco_centavos
-----------+----------------
 confirmed |          10000
 confirmed |          10000
 confirmed |          15000
(3 rows)
```

**Esperado x obtido:** painel com Confirmados `3` e Receita `R$ 350,00` (100 + 100 + 150, preço
vigente por compra). (ok) (R03, R12)

---

## X19 — E19 F4→F1 (a contagem que F1 usa para recusar a lotação é esta) — **APROVADO**

Executado **como o item está escrito**: evento **próprio** do item (criado e publicado com o helper
`novo_evento` do contrato), uma compra `confirmed` (`0001`) e uma `pending` (`0004`), as duas ocupando
a vaga:

```
EX19=evt_6q6cvf
T1(confirma)=tkt_necntm
T2(pendente)=tkt_pynct8
status T1=confirmed  T2=pending
-- ocupadas (esperado 2) --
 count
-------
     2
(1 row)

-- editar lotacao=1 (esperado 400) --
400
-- editar lotacao=2 (esperado 303) --
303
-- lotacao final (esperado 2) --
 lotacao
---------
       2
(1 row)
```

**Esperado x obtido:** `400` na lotação `1` e `303` na lotação `2`, no evento próprio do item — a
recusa de F1 usa a **contagem** que F4 deriva (`vagas_ocupadas`, R05): são **duas** porque a `pending`
ocupa. Se quem contasse fosse F1, a pendente não contaria e a lotação `1` passaria. Lotação final
`2`. (ok) (R03, R05)

**Diferença para a rodada 4:** na rodada 4 o X19 reusava o `$E10` do X05 (lotação 5, uma só compra
confirmada) e, na posição em que estava, produzia `count=1` e `303` na lotação `1` — falha por
encadeamento, não por defeito. O item reescrito cria o próprio evento, e os números agora batem
exatamente com o esperado. **Ressalva resolvida.**

---

## Gates (pré-requisito 4 do contrato)

```
GATES_PROJETO=catraca-gates-avf4r5 GATES_WEB_PORT=8157 GATES_GATEWAY_PORTA=8158 GATES_DB_PORT=5454 ./scripts/gates.sh
==> Gates: lint (ruff)
All checks passed!
==> Gates: testes automatizados (pytest)
151 passed in 210.36s (0:03:30)
==> Gates: passou
```

Rodei os gates com nome de projeto/portas isolados (`catraca-gates-avf4r5`, 8157/8158/5454) para não
colidir com outros avaliadores na mesma máquina. Lint limpo e suíte completa verde (**151 passed**).

---

## Encerramento do ambiente

O ambiente foi derrubado ao fim com
`WEB_PORT=8120 GATEWAY_PORTA=8220 DB_PORT=5520 COMPOSE_PROJECT_NAME=catraca-av-f4r5 ./scripts/down.sh`
(nenhum container do projeto `catraca-av-f4r5` restou). Nada foi commitado; a única escrita no
repositório foi este relatório.
