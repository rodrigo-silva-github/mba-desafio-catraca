# Relatório de avaliação — F3 (Pagamentos: gateway simulado e resposta assíncrona) — rodada 3

- **Data:** 2026-12-23 (UTC; `date -u` = `Wed Dec 23 11:51:05 PM UTC 2026` no início)
- **Commit avaliado:** `48dacb5e79d78f8b0e1f1b26b6e3cfa2f0f91895` (confirmado com `git -C .worktrees/avaliacao-f3 rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F3-pagamentos/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f3`, projeto compose `catraca-av3`, produto em `http://localhost:8113`, gateway em `http://localhost:8213`, banco na porta `5513`. `GATEWAY_SPEED=normal` (modo padrão do avaliador).

## Resumo

Os **11 itens verificáveis** (F3-C1 a F3-C8, X04, X05, X13) foram executados, na ordem, contra o
produto real no modo padrão: **11 aprovados, 0 reprovados**. Nenhum item ficou sem execução.

A suíte automatizada da feature passou (**14/14**) rodada diretamente contra o ambiente no ar. Os
gates completos do projeto (lint + **151** testes, commit `618c546`) foram rodados pelo **coordenador**
— registro como **contexto de terceiro, não fui eu** (commits diferentes: os gates em `618c546`, eu em
`48dacb5`).

O produto cumpre o que a feature promete: o gateway decide pelo final do cartão, a compra responde
`202` sem esperar o gateway, o callback é idempotente, e uma resposta tardia do gateway (inclusive com
`entregue: true`) **não** ressuscita ingresso de evento cancelado.

## Pré-requisitos de ambiente (conferidos)

- Subida (prefixo inline, sem `export`): `WEB_PORT=8113 GATEWAY_PORTA=8213 DB_PORT=5513
  COMPOSE_PROJECT_NAME=catraca-av3 GATEWAY_SPEED=normal docker compose up -d --build --wait` →
  `Container catraca-av3-app-1 Healthy` / `catraca-av3-db-1 Healthy` / `catraca-av3-gateway-1 Healthy`.
- Portas publicadas:
```
catraca-av3-app-1     0.0.0.0:8113->8000/tcp
catraca-av3-db-1     0.0.0.0:5513->5432/tcp
catraca-av3-gateway-1 0.0.0.0:8213->8099/tcp
```
- Gateway no modo padrão e produto de pé:
```
$ curl -s "$GW/saude"
{"status":"ok","modo":"normal"}
$ curl -s -o /dev/null -w "%{http_code}" "$WEB/entrar"   → 200
$ curl -s -o /dev/null -w "%{http_code}" -b /tmp/catraca-f3-orgA.txt "$WEB/organizador/eventos" → 200
```
- Login do organizador A e do participante OK (arquivos de cookie privados desta feature,
  `/tmp/catraca-f3-orgA.txt` e `/tmp/catraca-f3-part.txt`, como o contrato manda).
- Sem vazamento de variável para a sessão compartilhada: `env | grep -E 'COMPOSE_PROJECT_NAME|WEB_PORT|GATEWAY_PORTA'` na sessão do shell → *(sessão compartilhada limpa)*. Todo comando foi rodado com o prefixo inline.

## Item a item

### F3-C1 — O gateway decide pelo final do cartão
- **Veredito:** aprovado
- **Comando/efeito:** `novo_evento 10 10.00` + 5 `compra_api` (0001, 0002, 0009); `sleep 6`; depois
  `compra_api` (0003, 0004); `sleep 41`.
- **Evidência:**
```
evento=evt_aka89z (criado em 23:52:03)
tkt_2gwats -> confirmed      # final 0001
tkt_x4ws7u -> declined       # final 0002
tkt_4ankfc -> declined       # final 0009 (outro final)
lentos iniciados em 23:52:09
tkt_dm2bbb -> confirmed      # final 0003
tkt_5thcgn -> declined       # final 0004
```
Os cinco veredictos batem com a tabela do brief.

### F3-C2 — O atraso padrão segue a tabela do brief
- **Veredito:** aprovado
- **Comando/efeito:** leitura do `atraso_ms` sorteado no `202` do gateway (determinística, sem
  `sleep` de borda), via `atraso_ms_do_gateway "$(referencia_do_ingresso $T)"`; depois as duas
  transições com `espera_status`.
- **Evidência:**
```
GATEWAY_SPEED: .env.example:GATEWAY_SPEED=normal | compose.yaml:      GATEWAY_SPEED: ${GATEWAY_SPEED:-normal}
modo /saude: {"status":"ok","modo":"normal"}
evento=evt_6gbrn2
0001 tkt=tkt_mf8zcc ref=cob_amjgwzym atraso_ms=3924      # 2000..5000 ✔
0003 tkt=tkt_kjq9pv ref=cob_msannm87 atraso_ms=31553     # 30000..40000 ✔
0001 -> confirmed
0003 -> confirmed
```
`0001`: `atraso_ms=3924` ∈ **[2000, 5000]** e confirmou dentro do teto (10 s). `0003`:
`atraso_ms=31553` ∈ **[30000, 40000]** e confirmou dentro do teto (50 s). Modo vigente `normal`.

### F3-C3 — A compra é respondida sem esperar o gateway
- **Veredito:** aprovado
- **Comando/efeito:** `time curl ... purchases` com o cartão lento `0003`; leitura do corpo e do banco.
- **Evidência:**
```
evento=evt_4xpn6v
202

real    0m0.085s
user    0m0.001s
sys     0m0.001s
body: {"ticketId":"tkt_w3zfy3","code":"WXWKPJ6Y","status":"pending"}
status na resposta: pending
     id     | status  |  canal
------------+---------+---------
 tkt_w3zfy3 | pending | partner
```
`202` em **85 ms** contra um cartão que decide em 30–40 s; a resposta é `pending` e o ingresso no
banco também. (R06)

### F3-C4 — Aprovado vira `confirmed`; recusado vira `declined` e libera a vaga
- **Veredito:** aprovado
- **Comando/efeito:** evento com lotação 1; compra `0002` (recusa); contagem de ocupadas; compra `0001`
  (aprova).
- **Evidência:**
```
evento=evt_kg9psv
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
evento=evt_z956mx
antes: confirmed
REF=cob_yaa7c5k4
callback (approved de novo) http: 200
depois: confirmed
  status
-----------
 confirmed
--- resultado CONTRÁRIO (declined) ---
callback (declined) http: {"resultado":"ignorado_status"} body_http=200
depois do contrário: confirmed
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
evento=evt_3mq7sn ticket=tkt_p98d7y compra em 23:54:29
cancelar http=303
cancelado em 23:54:29; aguardando 45s...
F3-C6 status: cancelled   (em 23:55:14)
```
45 s depois, o ingresso continua `cancelled`. Reforço (a resposta **chegou** e foi ignorada): a
cobrança do gateway para essa referência veio `approved, entregue:true`:
```
$ curl -s "$GW/cobrancas" | jq -c --arg r cob_fsub7r9m '.[]|select(.referencia==$r)|{resultado,atraso_ms,entregue,entregue_em}'
{"referencia":"cob_fsub7r9m","resultado":"approved","atraso_ms":31145,"entregue":true,"entregue_em":"2026-12-23T23:55:00.905490+00:00","recebida_em":"2026-12-23T23:54:29.696562+00:00"}
```
(R11; F7 na main)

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
> (`WEB_PORT=8113 GATEWAY_PORTA=8213 DB_PORT=5513 COMPOSE_PROJECT_NAME=catraca-av3 GATEWAY_SPEED=normal`),
> como exige o ambiente de onda paralela (o `compose.yaml` traz `name: catraca` fixo; sem o prefixo, a
> subida miraria o projeto `catraca` de outro avaliador — ver *Achados*). Fora isso, o comando é o do
> contrato.

### F3-C8 — Cartão fora do formato de 16 dígitos é rejeitado antes de criar ingresso
- **Veredito:** aprovado
- **Comando/efeito:** API com `cardNumber:"123"`; vitrine com `cartao=123`; contagem de ingressos.
- **Evidência:**
```
evento=evt_dggd8t
--- API cardNumber 123 ---
{"error":"invalid_request"}
422
--- vitrine cartao 123 ---
400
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
evento=evt_kb5e57 ticket=tkt_rs5bur (compra em 23:54:29)
 status  | referencia_pagamento
---------+----------------------
 pending | cob_5k79g456
```
Imediatamente após a compra o ingresso está `pending` e `referencia_pagamento` **não é nulo** (o
produto obteve a referência — o gateway foi acionado). (R06)

### X05 — E05 F3→F4 (aprovado sai de `pending` para `confirmed` em até 5 s)
- **Veredito:** aprovado
- **Comando/efeito:** o teto conta **da compra** (`INICIO=$(date +%s%N)`), com o cartão rápido `0001`;
  `espera_status $T confirmed 6`; tempo medido em ms.
- **Evidência:**
```
evento=evt_5sh77n (lotação 5, preço 100,00)
gastou 2965 ms
status: confirmed
 count
-------
     1
(1 row)
```
**2965 ms ≤ 5000 ms** contados da compra; status `confirmed` e contagem de confirmados do evento `1`.
Depende de F4 (onda 2). (R08, R12)

### X13 — E13 F3→F7 (resposta tardia de `0004` não tira o `cancelled`)
- **Veredito:** aprovado
- **Comando/efeito:** compra `0004` (recusa, mas lenta); cancelamento do evento; `sleep 45`; status; e
  a cobrança do gateway com `entregue`/`entregue_em`.
- **Evidência:**
```
evento=evt_qysteq ticket=tkt_6bkn29 compra em 23:54:30
cancelar http=303
cancelado em 23:54:30; aguardando 45s...
X13 status: cancelled   (em 23:55:15)
ref=cob_pabc3ttb
{"resultado":"declined","entregue":true,"entregue_em":"2026-12-23T23:55:00.706602+00:00"}
```
45 s depois o ingresso continua `cancelled`. E o `entregue: true` com `entregue_em` de **23:55:00**
(posterior ao cancelamento, às 23:54:30) prova que a recusa tardia **chegou** ao produto e foi
**ignorada**. (R11; F7 na main)

## Testes automatizados (evidência adicional)

- Feature (modo padrão, direto contra o ambiente no ar):
```
$ docker compose --profile testes run --rm --no-deps testes pytest -q -p no:cacheprovider /testes/test_f3_pagamentos.py
..............                                                           [100%]
14 passed in 50.86s
```
- Gates completos do projeto (lint + 151 testes): **não executados por mim** — rodados pelo
  **coordenador** no commit `618c546` (contexto de terceiro). O contrato do coordenador pediu
  explicitamente para que eu não rodasse `./scripts/gates.sh` (cinco suítes simultâneas derrubam a
  máquina compartilhada).

## Itens não verificáveis por comando (inspeção)

- **"Nada de PAN persistido"** (decisão 9): `\d ingressos` não tem coluna de número de cartão — só
  `final_cartao text` — e os valores guardados são os 4 dígitos:
```
$ psql -c "\d ingressos" | grep -iE 'cartao|pan|numero|card'
 final_cartao           | text
$ psql -c "select id, status, final_cartao, referencia_pagamento from ingressos order by criado_em desc limit 6;"
     id     |  status   | final_cartao | referencia_pagamento
------------+-----------+--------------+----------------------
 tkt_gvze8x | confirmed | 0001         | cob_vxmznw6n
 tkt_6bkn29 | cancelled | 0004         | cob_pabc3ttb
 tkt_rs5bur | confirmed | 0003         | cob_5k79g456
 tkt_p98d7y | cancelled | 0003         | cob_fsub7r9m
 tkt_zs3gxq | confirmed | 0001         | cob_yaa7c5k4
 tkt_7wnjp6 | confirmed | 0001         | cob_2hyzyvtd
```
- **"O resultado do gateway é agendado, não um `sleep` interno"**: conferido por inspeção do código do
  serviço. `gateway/gateway/main.py` responde `202` na hora e dispara a entrega em segundo plano
  (`POST /cobrancas` faz `asyncio.create_task(_decidir_depois(cobranca))`, dormindo o atraso **fora** do
  caminho de resposta); a decisão vem de `gateway/gateway/regras.py` (`TABELA` final→resultado/faixa).
  Confirmado na prática: o `202` do F3-C3 saiu em **85 ms** para um cartão de 30–40 s.
- **"A referência é gerada pelo produto"**: conferido pelo formato `cob_…` na coluna
  `referencia_pagamento` (ex.: `cob_5k79g456`, `cob_pabc3ttb`), gravada por F4 antes de acionar o
  gateway.

## Achados e observações (não são defeitos do produto)

1. **O passo `./scripts/up.sh` do item F3-C7, escrito literalmente, mira o projeto errado.**
   `compose.yaml` traz `name: catraca` fixo. Sem o prefixo `COMPOSE_PROJECT_NAME=catraca-av3`, o
   `./scripts/up.sh` (e qualquer `docker compose` no worktree) opera no projeto **`catraca`** — o mesmo
   de outro avaliador na máquina — e não no projeto do worktree. Na onda paralela isso colide. Rodei o
   passo com o prefixo inline (só as portas/projeto trocados), como o ambiente de onda exige; a
   avaliação em si não foi afetada.

2. **Os dois defeitos apontados na rodada anterior do contrato estão corrigidos nesta versão.**
   (a) Os arquivos de cookie agora são privados da feature (`/tmp/catraca-f3-orgA.txt`,
   `/tmp/catraca-f3-part.txt`) — não colidiram com avaliadores irmãos durante toda a bateria.
   (b) O F3-C2 não usa mais uma sonda fixa de 36 s (que caía dentro da janela aleatória de 30–40 s);
   agora lê o `atraso_ms` que o gateway sorteou e devolveu no `202`, o que prova a faixa de forma
   determinística.

3. **Observação de visor (não é defeito):** os comandos usam `$KEY` para o cabeçalho `X-Api-Key`; a
   ferramenta de leitura exibe parte desse cabeçalho como `***`, deixando a aspa parecer quebrada. O
   arquivo está correto — usei `$KEY` e **não** registro isso como defeito.
