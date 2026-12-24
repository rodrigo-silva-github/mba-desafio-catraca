# Relatório de avaliação — F3 (Pagamentos: gateway simulado e caminho de resposta) — rodada 4

- **Data:** 2026-12-24 (UTC; `date -u` = `Thu Dec 24 01:36:29 AM UTC 2026` no fim da bateria)
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (confirmado com `git -C .worktrees/avaliacao-f3 rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F3-pagamentos/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f3`, projeto compose `catraca-av-f3`, produto em `http://localhost:8113`, gateway em `http://localhost:8213`, banco na porta `5513`. `GATEWAY_SPEED=normal` (modo padrão do avaliador).

## Resumo

Os **11 itens verificáveis** do contrato (F3-C1 a F3-C8, X04, X05, X13) foram executados, na ordem,
contra o produto real no modo padrão: **11 aprovados, 0 reprovados**. Nenhum item ficou sem execução.

> Nota sobre os cross-feature: o pedido citou "X04, X05, X06", mas o contrato de **F3** cobre
> **X04, X05 e X13** (linha 9: "E04, E05, E13"). O **X06** é relação de **F1→F5** (E06, rascunho fora
> da API) e vive no contrato de F1/F5, não no de F3. Executei **todos** os cross-feature do contrato de
> F3 (X04, X05, X13).

O ponto que mudou nesta rodada (**X05**) foi conferido exatamente como está escrito: a medição **não**
usa o relógio da sondagem, e sim o intervalo que o produto persiste
(`resposta_do_gateway_em - criado_em`, dois `now()` do banco). O número que saiu foi **4021 ms** ≤
5000 ms.

A suíte automatizada da feature passou (**14/14**) rodada contra o ambiente no ar. Os gates completos
do projeto **não** foram executados por mim (ambiente de onda paralela, com outros avaliadores na
mesma máquina); o contrato da feature não os exige.

## Pré-requisitos de ambiente (conferidos)

- Subida (prefixo inline, sem `export`):
  `WEB_PORT=8113 GATEWAY_PORTA=8213 DB_PORT=5513 COMPOSE_PROJECT_NAME=catraca-av-f3 ./scripts/up.sh`
  → `Container catraca-av-f3-app-1 Healthy` / `catraca-av-f3-db-1 Healthy` / `catraca-av-f3-gateway-1 Healthy`;
  seed confirmada idempotente (`seed ok`).
- Gateway no modo padrão e produto de pé:
```
$ curl -s "$GATEWAY/saude"
{"status":"ok","modo":"normal"}
$ curl -s -o /dev/null -w "%{http_code}" "$WEB/entrar"                                    → 200
$ curl -s -o /dev/null -w "%{http_code}" -b /tmp/catraca-f3-orgA.txt "$WEB/organizador/eventos" → 200
```
- Login do organizador A e do participante OK (arquivos de cookie privados desta feature,
  `/tmp/catraca-f3-orgA.txt` e `/tmp/catraca-f3-part.txt`, como o contrato manda) — HTTP `303` nos
  dois `POST /entrar`.
- Sem vazamento de variável para a sessão compartilhada: as portas/projeto foram passados **inline** em
  cada comando, nunca com `export`.

## Item a item

### F3-C1 — O gateway decide pelo final do cartão
- **Veredito:** aprovado
- **Comando/efeito:** `novo_evento 10 10.00` + 3 `compra_api` (0001, 0002, 0009); `sleep 6`; depois
  `compra_api` (0003, 0004); `sleep 41`.
- **Evidência:**
```
EC=evt_frbkku
T1=tkt_gw62js T2=tkt_5vu5vv TX=tkt_27vwxe
tkt_gw62js -> confirmed      # final 0001
tkt_5vu5vv -> declined       # final 0002
tkt_27vwxe -> declined       # final 0009 (outro final)
T3=tkt_efjbtr T4=tkt_ahacqv
tkt_efjbtr -> confirmed      # final 0003
tkt_ahacqv -> declined       # final 0004
```
Os cinco veredictos batem com a tabela do brief (0001/0003 aprovam; 0002/0004/outros recusam).

### F3-C2 — O atraso padrão segue a tabela do brief
- **Veredito:** aprovado
- **Comando/efeito:** leitura do `atraso_ms` sorteado no `202` do gateway (determinística, sem
  `sleep` de borda), via `atraso_ms_do_gateway "$(referencia_do_ingresso ...)"`; depois as duas
  transições com `espera_status`.
- **Evidência:**
```
GATEWAY_SPEED: .env.example:GATEWAY_SPEED=normal | compose.yaml:      GATEWAY_SPEED: ${GATEWAY_SPEED:-normal}
modo /saude: {"status":"ok","modo":"normal"}
EC=evt_nhhjes
0001 tkt=tkt_7qd3gq ref=cob_dxqrubpd atraso_ms=4299      # 2000..5000 ✔
0003 tkt=tkt_uhyznk ref=cob_27b3525z atraso_ms=34771     # 30000..40000 ✔
0001 -> confirmed
0003 -> confirmed
```
`0001`: `atraso_ms=4299` ∈ **[2000, 5000]** e confirmou dentro do teto (10 s). `0003`:
`atraso_ms=34771` ∈ **[30000, 40000]** e confirmou dentro do teto (50 s). Modo vigente `normal`.

### F3-C3 — A compra é respondida sem esperar o gateway
- **Veredito:** aprovado
- **Comando/efeito:** `time curl ... purchases` com o cartão lento `0003`; leitura do corpo e do banco.
- **Evidência:**
```
EC=evt_pcw9hv
202

real    0m0.032s
user    0m0.000s
sys     0m0.003s
body: {"ticketId":"tkt_bbx6dw","code":"N8HXGP6X","status":"pending"}
status na resposta: pending
     id     | status
------------+---------
 tkt_bbx6dw | pending
```
`202` em **32 ms** contra um cartão que decide em 30–40 s; a resposta é `pending` e o ingresso no
banco também. (R06)

### F3-C4 — Aprovado vira `confirmed`; recusado vira `declined` e libera a vaga
- **Veredito:** aprovado
- **Comando/efeito:** evento com lotação 1; compra `0002` (recusa); contagem de ocupadas; compra `0001`
  (aprova).
- **Evidência:**
```
EC=evt_7hftum
0002 -> declined
 count
-------
     0
(1 row)
0001 -> confirmed
```
A recusa libera a vaga (contagem de `pending`+`confirmed` volta a `0`) e a aprovação confirma. (R08)

### F3-C5 — O callback é idempotente
- **Veredito:** aprovado
- **Comando/efeito:** aplica `approved` de novo e depois o resultado contrário (`declined`).
- **Evidência:**
```
EC=evt_ff4u8p
antes: confirmed
REF=cob_pn4qdcdj
--- 2a aplicacao (approved) ---
{"resultado":"ignorado_status"}
http=200
depois: confirmed
  status
-----------
 confirmed
--- resultado CONTRARIO (declined) ---
{"resultado":"ignorado_status"}
http=200
depois do contrario: confirmed
  status
-----------
 confirmed
```
A reaplicação (mesmo do resultado contrário) é no-op: HTTP `200`, corpo `ignorado_status`, status
inalterado. (R08)

### F3-C6 — Resposta tardia após cancelamento não muda o status
- **Veredito:** aprovado
- **Comando/efeito:** compra `0003` (aprova, mas lento); cancelamento do evento em seguida; `sleep 45`.
- **Evidência:**
```
EC=evt_fnuyr7 T=tkt_qrww5f compra em 01:33:05
cancelar http=303
cancelado em 01:33:05; aguardando 45s...
F3-C6 status: cancelled   (em 01:33:50)
{"referencia":"cob_3brfka9g","resultado":"approved","atraso_ms":38624,"entregue":true,"entregue_em":"2026-12-24T01:33:43.817709+00:00"}
```
45 s depois, o ingresso continua `cancelled`. Reforço (a resposta **chegou** e foi ignorada): a
cobrança do gateway para essa referência veio `approved, entregue:true`, com `entregue_em` de
**01:33:43** — posterior ao cancelamento, às **01:33:05**. (R11; F7 na main)

### F3-C7 — O modo padrão roda sem nenhuma chave real
- **Veredito:** aprovado
- **Comando/efeito:** o `grep` de provedores reais e uma subida extra (`./scripts/up.sh`).
- **Evidência:**
```
$ grep -RIn -Ei 'stripe|mercadopago|pagarme|api[_-]?key.*pag|secret.*pay' app gateway compose.yaml .env.example
nenhuma chave de pagamento
$ grep -nE 'PARTNER_API_KEY' compose.yaml app/catraca/config.py .env.example
compose.yaml:64:      PARTNER_API_KEY: ${PARTNER_API_KEY:-catraca-parceiro-local}
compose.yaml:95:      PARTNER_API_KEY: ${PARTNER_API_KEY:-catraca-parceiro-local}
app/catraca/config.py:40:    partner_api_key=_texto("PARTNER_API_KEY", "catraca-parceiro-local"),
.env.example:15:PARTNER_API_KEY=catraca-parceiro-local
$ ./scripts/up.sh   → subiu no modo simulado
==> Pronto.
    produto ................. http://localhost:8113
    API de parceiros ........ http://localhost:8113/api/partner/events
    gateway simulado ........ http://localhost:8213
```
Nenhuma referência a provedor real; a única chave é a de parceiro (`PARTNER_API_KEY`); o produto sobe
e opera no modo simulado. (harness)

> Nota de execução: o passo `./scripts/up.sh` foi rodado **com o prefixo inline**
> (`WEB_PORT=8113 GATEWAY_PORTA=8213 DB_PORT=5513 COMPOSE_PROJECT_NAME=catraca-av-f3 GATEWAY_SPEED=normal`),
> como exige o ambiente de onda paralela (o `compose.yaml` traz `name: catraca` fixo na linha 15; sem o
> prefixo, a subida miraria o projeto `catraca` de outro avaliador — ver *Achados*). Fora isso, o
> comando é o do contrato.

### F3-C8 — Cartão fora do formato de 16 dígitos é rejeitado antes de criar ingresso
- **Veredito:** aprovado
- **Comando/efeito:** API com `cardNumber:"123"`; vitrine com `cartao=123`; contagem de ingressos.
- **Evidência:**
```
EC=evt_vxk4fr
--- API cardNumber 123 ---
{"error":"invalid_request"}
http=422
--- vitrine cartao 123 ---
http=400
--- contagem de ingressos ---
 count
-------
     0
(1 row)
```
API `422 {"error":"invalid_request"}`, vitrine `400` e **nenhum** ingresso criado (contagem `0`). (brief)

### X04 — E04 F4→F3 (o gateway recebe a solicitação logo após a compra)
- **Veredito:** aprovado
- **Comando/efeito:** compra `0003` (lento) e leitura imediata da linha do banco.
- **Evidência:**
```
EC=evt_3ufu6j
T=tkt_tp9s3d (compra em 01:34:17)
 status  | referencia_pagamento
---------+----------------------
 pending | cob_npb54rg7
```
Imediatamente após a compra o ingresso está `pending` e `referencia_pagamento` **não é nulo** (o
produto obteve a referência — o gateway foi acionado). (R06)

### X05 — E05 F3→F4 (aprovado sai de `pending` para `confirmed` em até 5 s)
- **Veredito:** aprovado
- **Comando/efeito:** o teto é medido pelo **intervalo que o produto registra** — `SELECT round(extract(epoch from (resposta_do_gateway_em - criado_em)) * 1000)` — e **não** pelo relógio da
  sondagem; com o cartão rápido `0001` e `espera_status $T confirmed 6`.
- **Evidência:**
```
EC=evt_r8fse7 (lotacao 5, preco 100)
T=tkt_3658fw
intervalo_ms (resposta_do_gateway_em - criado_em):
 round
-------
  4021
(1 row)

status: confirmed
 count
-------
     1
(1 row)

--- detalhe completo da linha ---
     id     |  status   |          criado_em           |    resposta_do_gateway_em     | intervalo_ms
------------+-----------+------------------------------+-------------------------------+--------------
 tkt_3658fw | confirmed | 2026-12-24 01:34:20.95133+00 | 2026-12-24 01:34:24.972295+00 |         4021
```
O número que X05 cobra — **4021 ms ≤ 5000 ms**, medido de `criado_em` a `resposta_do_gateway_em`
(ambos do relógio do banco) — está dentro do teto; o status virou `confirmed` e a contagem de
confirmados do evento é `1`. Depende de F4 (onda 2). (R08, R12)

### X13 — E13 F3→F7 (resposta tardia de `0004` não tira o `cancelled`)
- **Veredito:** aprovado
- **Comando/efeito:** compra `0004` (recusa, mas lenta); cancelamento do evento; `sleep 45`; status; e
  a cobrança do gateway com `entregue`/`entregue_em`.
- **Evidência:**
```
EC=evt_vv5cdd T=tkt_d79gz5 compra em 01:34:31
cancelar http=303
cancelado em 01:34:31; aguardando 45s...
X13 status: cancelled   (em 01:35:16)
{"resultado":"declined","entregue":true,"entregue_em":"2026-12-24T01:35:01.889928+00:00","atraso_ms":30555}
```
45 s depois o ingresso continua `cancelled`. E o `entregue: true` com `entregue_em` de **01:35:01**
(posterior ao cancelamento, às **01:34:31**) prova que a recusa tardia **chegou** ao produto e foi
**ignorada**. (R11; F7 na main)

## Testes automatizados (evidência adicional)

- Feature (modo padrão, contra o ambiente no ar):
```
$ docker compose --profile testes run --rm --no-deps testes pytest -q -p no:cacheprovider /testes/test_f3_pagamentos.py
..............                                                           [100%]
14 passed in 49.52s
```
- Gates completos do projeto (lint + suíte inteira): **não executados por mim** — ambiente de onda
  paralela (avaliadores de F1 e F2 na mesma máquina). O contrato de F3 não os exige.

## Itens não verificáveis por comando (inspeção)

- **"Nada de PAN persistido"** (decisão 9): `\d ingressos` não tem coluna de número de cartão — só
  `final_cartao text` — e os valores guardados são os 4 dígitos:
```
$ psql -c "\d ingressos" | grep -iE 'cartao|pan|numero|card|referencia'
 final_cartao           | text
 referencia_pagamento   | text
    "ingressos_referencia" btree (referencia_pagamento)
$ psql -c "select id,status,final_cartao,referencia_pagamento from ingressos order by criado_em desc limit 5;"
      id      |  status   | final_cartao | referencia_pagamento
--------------+-----------+--------------+----------------------
 tkt_yrm85h   | cancelled | 0004         | cob_rfmd22jk
 tkt_n9xf77   | confirmed | 0001         | cob_ngkkrsa3
 tkt_ty5gtd   | confirmed | 0003         | cob_y2mxjzxu
 tkt_00b3e9f7 | cancelled | 0001         | cob_dcaaefb5667b
 tkt_f078fbc1 | confirmed | 0001         | cob_ded04bff01df
```
- **"O resultado do gateway é agendado, não um `sleep` interno"**: conferido por inspeção do código do
  serviço. `gateway/gateway/main.py:142` declara `POST /cobrancas` com `status_code=202`; o corpo de
  `receber_cobranca` (linha 143) responde **imediatamente** e dispara `asyncio.create_task(_decidir_depois(cobranca))`
  (linha 172), que só então dorme o atraso (linha 129) — a espera fica **fora** do caminho de resposta.
  A decisão vem de `gateway/gateway/regras.py` (`TABELA` final→resultado/faixa). Confirmado na prática:
  o `202` do F3-C3 saiu em **32 ms** para um cartão de 30–40 s.
- **"A referência é gerada pelo produto"**: conferido pelo formato `cob_…` na coluna
  `referencia_pagamento` (ex.: `cob_npb54rg7`, `cob_dxqrubpd`), gravada por F4 antes de acionar o
  gateway.

## Achados e observações (não são defeitos do produto)

1. **O passo `./scripts/up.sh` do item F3-C7, escrito literalmente, mira o projeto errado.**
   `compose.yaml` traz `name: catraca` fixo (linha 15). Sem o prefixo `COMPOSE_PROJECT_NAME=catraca-av-f3`,
   o `./scripts/up.sh` (e qualquer `docker compose` no worktree) opera no projeto **`catraca`** — o
   mesmo de outro avaliador na máquina — e não no projeto do worktree. Na onda paralela isso colide.
   Rodei o passo com o prefixo inline (só as portas/projeto trocados), como o ambiente de onda exige; a
   avaliação em si não foi afetada. (Mesmo achado da rodada anterior — permanece.)

2. **Observação de visor (não é defeito):** os comandos usam `$KEY` para o cabeçalho `X-Api-Key`; a
   ferramenta de leitura exibe parte desse cabeçalho como `***`, deixando a aspa parecer quebrada. O
   arquivo está correto — usei `$KEY` e **não** registro isso como defeito do contrato.

3. **Mudança do X05 conferida:** nesta rodada o teto deixou de ser medido pelo relógio da sondagem e
   passou a ser o intervalo persistido pelo produto (`resposta_do_gateway_em - criado_em`). Rodei o
   comando exatamente como escrito e o número saiu **4021 ms** (≤ 5000). O gatilho da mudança está em
   `gateway/gateway/regras.py`: a faixa curta desconta `MARGEM_DO_CALLBACK = 0.5` do teto
   (`maximo -= MARGEM_DO_CALLBACK`, linhas 36/59-60), de modo que o atraso sorteado de `0001` cai em
   [2,0 s, 4,5 s] e a volta do callback ainda cabe nos 5 s — leitura consistente com o `atraso_ms=4299`
   observado no F3-C2.
