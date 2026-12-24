# Avaliação — F5 (API de parceiros) — rodada 3

**Data:** 2026-12-23 23:53 UTC (`date -u`)
**Commit avaliado:** `48dacb5e79d78f8b0e1f1b26b6e3cfa2f0f91895` (`git rev-parse HEAD`)
**Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
**Modelo:** deepseek/deepseek-v4.1-flash
**Contrato:** `features/F5-api-parceiros/contrato.md`
**Ambiente:** worktree `.worktrees/avaliacao-f5`, projeto compose `catraca-av5`, produto/API em
`http://localhost:8115` (rotas de parceiro sob `/api/partner`), gateway em `http://localhost:8215`,
`GATEWAY_SPEED=normal`. Contrato executado **como um estranho**, na ordem indicada
(`F5-C1 → F5-C2 → F5-C3 → F5-C4 → F5-C5 → X06 → X07 → F5-C6`), trocando apenas as portas.

**Contexto de terceiro (não fui eu):** os gates do projeto (lint limpo + 151 testes) foram rodados
pelo coordenador no commit `618c546` — cito como contexto, não como verificação própria desta rodada.

**Nota de método (não é defeito de contrato):** os nomes de arquivo temporário do contrato
(`/tmp/f5-lista.json`, `/tmp/f5-ticket.json`) foram prefixados com `av5` (`/tmp/av5-f5-lista.json`,
`/tmp/av5-f5-ticket.json`). A sessão de terminal é compartilhada entre avaliadores; sem a prefixação,
o `curl` de um avaliador poderia sobrescrever o arquivo entre o `curl` e o `jq` de outro. Nenhum
comando, verificação ou troca de porta foi alterado além disso. A chave continua vindo de `$KEY`
(`catraca-parceiro-local`, lida do README); a aspa "quebrada" nas linhas com `X-Api-Key:` é o artefato
de visor já documentado e não foi registrada como defeito.

## Subida e estado de partida

Subida (prefixo inline, sem `export`), que concluiu saudável (`app/db/gateway Healthy`):

```
WEB_PORT=8115 GATEWAY_PORTA=8215 DB_PORT=5515 COMPOSE_PROJECT_NAME=catraca-av5 GATEWAY_SPEED=normal \
  docker compose up -d --build --wait
→ Container catraca-av5-db-1 Healthy
  Container catraca-av5-gateway-1 Healthy
  Container catraca-av5-app-1 Healthy
```

A seed cria só os usuários; rodei o **Caminho manual** do contrato (E1 publicado, lotação 3, R$ 100,00,
com vaga; E_DRAFT rascunho; E_CHEIO publicado, lotação 1, lotado por uma compra da API). Ids criados:

```
E1=evt_tq4smp E_DRAFT=evt_knajef E_CHEIO=evt_znndxa
```

---

## F5-C1 — Só publicados não cancelados, com `availableSeats` de R05 — **APROVADO**

Comando: `curl -s -o /tmp/av5-f5-lista.json -w '%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/events"`

Status HTTP: `200`

Corpo completo:

```json
[
  {
    "id": "evt_tq4smp",
    "name": "E1 - Jazz no Porão",
    "startsAt": "2027-01-23T20:00:00-03:00",
    "priceCents": 10000,
    "availableSeats": 3
  },
  {
    "id": "evt_znndxa",
    "name": "E_CHEIO - Show Lotado",
    "startsAt": "2027-01-23T20:00:00-03:00",
    "priceCents": 2000,
    "availableSeats": 0
  }
]
```

Conferências:

- Só aparecem `published` não cancelados: E1 e E_CHEIO (o `$E_DRAFT` foi checado e **não** aparece:
  `jq 'map(select(.id=="evt_knajef"))'` → `[]`).
- Cada item tem exatamente as cinco chaves esperadas:
  `jq 'map(select(.id=="evt_tq4smp")) | .[0] | keys'` → `["availableSeats","id","name","priceCents","startsAt"]`.
- Tipos: `id` string, `startsAt` ISO-8601 com offset (`-03:00`), `priceCents` inteiro (`10000`), `availableSeats` inteiro.
- `availableSeats` = R05 (lotação − pendentes − confirmados): E1 lotação 3, sem compras → **3**;
  E_CHEIO lotação 1, 1 compra confirmada → **0**.

---

## F5-C2 — Compra nasce pendente e responde 202 — **APROVADO**

Comando: `POST $API/api/partner/events/$E1/purchases` com `{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}`

Saída real (corpo + status):

```
{"ticketId":"tkt_2jus2h","code":"Q485WDJ2","status":"pending"}
202
```

- HTTP `202`; corpo com exatamente três campos `["code","status","ticketId"]`; `code` com 8 caracteres
  (`Q485WDJ2`). A resposta chegou imediatamente (o `ticketId`/`code` guardados como `$T`/`$C`: `T=tkt_2jus2h`, `C=Q485WDJ2`),
  antes da decisão do gateway — confirmado depois pelo próprio status virar `confirmed`.

---

## F5-C3 — Ordem de validação: 422 → 404 → 409 — **APROVADO**

Saída real, na ordem:

```
(1) corpo inválido p/ evt inexistente: {"error":"invalid_request"}     [422]
(2) evento inexistente:                {"error":"event_not_available"} [404]
(2b) $E_DRAFT (rascunho):              {"error":"event_not_available"} [404]
(2c) evento CANCELADO:                 {"error":"event_not_available"} [404]
(3) $E_CHEIO sem vaga:                 {"error":"sold_out"}            [409]
```

- (1) prova que o corpo é validado **antes** de resolver o evento: `evt_naoexiste` + corpo `{"buyerEmail":"x"}`
  devolve `422 invalid_request`, não `404`.
- (2) evento inexistente, (2b) rascunho e (2c) cancelado devolvem o mesmo `404 event_not_available`.
  Como o estado de partida não tem evento cancelado, criei um evento temporário dedicado
  (`evt_d3xpux`: criado, publicado e cancelado) só para esta prova; ele não aparece na listagem por
  estar cancelado, então não contamina os itens seguintes.
- (3) `$E_CHEIO` (lotação 1, cheio) devolve `409 sold_out`.

---

## F5-C4 — Consulta do ingresso; inexistente dá 404 — **APROVADO**

Ingresso comprado **pela API** (`$T`):

```
GET /api/partner/tickets/tkt_2jus2h  → 200
{"ticketId":"tkt_2jus2h","code":"Q485WDJ2","eventId":"evt_tq4smp","status":"confirmed","checkedIn":false}
keys = ["checkedIn","code","eventId","status","ticketId"]
```

Ingresso inexistente:

```
GET /api/partner/tickets/tkt_inexistente  → 404
{"error":"ticket_not_found"}
```

Canal cruzado (a página da vitrine só expõe o `code`, não o `tkt_`, então li o id no banco — evidência
de banco é explicitamente admitida pelo `AGENTS.md`): comprei um ingresso **pela vitrine** num evento
temporário (`evt_w6jf8k`), com `canal=web`:

```
select id, codigo, evento_id, status, canal from ingressos where evento_id='evt_w6jf8k';
→ tkt_7cvxhk | 3F58NDQH | evt_w6jf8k | confirmed | web
```

Consulta do ingresso da vitrine pela API de parceiros:

```
GET /api/partner/tickets/tkt_7cvxhk  → 200
{"ticketId":"tkt_7cvxhk","code":"3F58NDQH","eventId":"evt_w6jf8k","status":"confirmed","checkedIn":false}
```

Formato idêntico para os dois canais; `status` no vocabulário, `checkedIn` booleano. O/A respondente
pode estranhar a checagem "de qualquer canal" — comprovei com um ingresso da API e um da vitrine.

---

## F5-C5 — Sem chave ou chave inválida: 401 nas três rotas — **APROVADO**

Saída real (seis chamadas):

```
sem chave (events):              {"error":"unauthorized"} [401]
chave errada (events):           {"error":"unauthorized"} [401]
sem chave (tickets/tkt_2jus2h):  {"error":"unauthorized"} [401]
chave errada (tickets/tkt_2jus2h): {"error":"unauthorized"} [401]
sem chave (POST purchases):      {"error":"unauthorized"} [401]
chave errada (POST purchases):   {"error":"unauthorized"} [401]
```

As duas `GET` e o `POST`. O `POST` foi chamado com corpo **válido** (`{"buyerEmail":"x@example.com","cardNumber":"4000000000000001"}`)
para provar que o `401` vem antes de tudo — devolveu `401`, sem criar ingresso.

---

## X06 — Rascunho fora da API; ao publicar, aparece com `availableSeats` — **APROVADO**

Criei com F1 um evento em rascunho (`evt_ednpw2`, lotação 5, R$ 40,00).

Antes de publicar:

```
GET /api/partner/events | jq --arg e evt_ednpw2 'map(select(.id==$e))'
→ []
```

Depois de publicar (`303`):

```
[{"id":"evt_ednpw2","name":"X06 - Rascunho","startsAt":"2027-01-23T20:00:00-03:00","priceCents":4000,"availableSeats":5}]
```

Enquanto `draft` o id **não** aparece; após publicar aparece na **mesma** chamada com
`availableSeats` = 5 = lotação 5 − 0 pendentes − 0 confirmados (R05).

---

## X07 — Compra pela API consome uma vaga — **APROVADO**

Saída real:

```
ANTES:  2
compra X07 (status): 202
{"ticketId":"tkt_t7x5ku","code":"AJXFUS6W","status":"pending"}
DEPOIS: 1
```

`availableSeats` de E1 caiu exatamente 1 (2 → 1) após a compra pela API — a compra ocupa vaga já na
criação `pending`.

---

## F5-C6 — Compra pela API conta em lotação, painel, check-in e cancelamento — **APROVADO**

Comprei E1 pela API (`202`, `ticketId=tkt_zpsztb`, `code=PDN7PQTT`, `pending`).

**(a) lotação** — `availableSeats` antes/depois:

```
ANTES=1   DEPOIS=0
```

**(b) painel** — painel de E1 (página de gestão, `data-painel`) imediatamente antes/depois da compra:

```
ANTES:  pendentes=0  confirmados=2  vagas=1
DEPOIS: pendentes=1  confirmados=2  vagas=0
```

Pendentes **+1**, como se esperava.

**(c) check-in** — aguardei a confirmação (cartão `0001`, confirmou em 1 s) e passei o `code` na página
de gestão como organizador A:

```
POST /organizador/eventos/evt_tq4smp/check-in (codigo=PDN7PQTT)
→ 303, location: /organizador/eventos/evt_tq4smp?checkin=Entrada+liberada
mensagem na página: "Entrada liberada"
GET /api/partner/tickets/tkt_zpsztb → {"status":"confirmed","checkedIn":true}
painel depois: confirmados=3 pendentes=0 check-ins=1 vagas=0 receita=R$ 300,00 estornados=0
```

**(d) cancelamento** — cancelei E1 (`303`, `location: …?recado=Evento+cancelado`). Transições dos três
ingressos de E1 (todos `canal=partner`, confirmados no banco):

```
tkt_zpsztb (F5-C6) -> {"status":"refunded","checkedIn":true}
tkt_2jus2h (F5-C2) -> {"status":"refunded","checkedIn":false}
tkt_t7x5ku (X07)   -> {"status":"refunded","checkedIn":false}

select id, status, canal, check_in_em is not null as checkin from ingressos where evento_id='evt_tq4smp';
→ tkt_2jus2h | refunded | partner | f
  tkt_t7x5ku | refunded | partner | f
  tkt_zpsztb | refunded | partner | t
```

E1 saiu da listagem da API (`map(select(.id==$E1))` → `[]`) e uma compra em E1 cancelado devolve
`404 {"error":"event_not_available"}`.

Para a comparação "como as da vitrine", cancelei também o evento temporário da vitrine e o ingresso
`canal=web` transicionou igual:

```
tkt_7cvxhk (canal=web) depois do cancelamento -> {"status":"refunded","checkedIn":false}
```

Ressalva do próprio contrato: a comprovação plena de "como as da vitrine" no cancelamento exige F7
presente e está no contrato de F7 (X12/X13); aqui se verifica o comportamento do ingresso da API
isoladamente — e ele transicionou igual ao da vitrine (`refunded` no cancelamento, `confirmed` com
`checkedIn` no check-in).

---

## Teste automatizado da feature

```
COMPOSE_PROJECT_NAME=catraca-av5 docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes/test_f5_api_parceiros.py
→ ............  [100%]
  12 passed in 5.64s
```

## Resumo

| Item | Veredito |
|---|---|
| F5-C1 — Só publicados com `availableSeats` de R05 | aprovado |
| F5-C2 — Compra responde 202 e nasce `pending` | aprovado |
| F5-C3 — Ordem 422 → 404 → 409 | aprovado |
| F5-C4 — Consulta do ingresso e `ticket_not_found` | aprovado |
| F5-C5 — 401 nas três rotas (sem chave / chave errada) | aprovado |
| F5-C6 — Compra da API conta em lotação, painel, check-in e cancelamento | aprovado |
| X06 (E06) — Rascunho fora da API; aparição ao publicar | aprovado |
| X07 (E07) — Compra da API reduz `availableSeats` | aprovado |

**Itens executados:** 8 de 8. **Aprovados:** 8. **Reprovados:** 0. **Não executados:** nenhum.

Suíte da feature: 12 testes, todos passando. Gates do projeto (lint + 151 testes) citados como contexto
de terceiro (rodados pelo coordenador no commit `618c546`), não verificados por mim nesta rodada.
