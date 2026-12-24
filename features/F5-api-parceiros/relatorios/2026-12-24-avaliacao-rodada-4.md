# Avaliação — F5 (API de parceiros) — rodada 4

**Data:** 2026-12-24 01:39 UTC (`date -u`)
**Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (`git rev-parse HEAD`, worktree `.worktrees/avaliacao-f5`)
**Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
**Modelo:** deepseek/deepseek-v4.1-flash
**Contrato:** `features/F5-api-parceiros/contrato.md`
**Ambiente:** worktree `.worktrees/avaliacao-f5` (branch `avaliacao/f5-rodada-4`), projeto compose
`catraca-av-f5`, produto/API em `http://localhost:8115` (rotas de parceiro sob `/api/partner`),
gateway simulado em `http://localhost:8215`, `GATEWAY_SPEED=normal`. Contrato executado **como um
estranho**, na ordem indicada (`F5-C1 → F5-C2 → F5-C3 → F5-C4 → F5-C5 → X06 → X07 → F5-C6`),
trocando apenas as portas.

**Nota de método (não é defeito de contrato):** os arquivos temporários do contrato
(`/tmp/f5-lista.json`, `/tmp/f5-ticket.json`) foram prefixados com `avf5`
(`/tmp/avf5-f5-lista.json`, `/tmp/avf5-f5-ticket.json`) porque a sessão de terminal é compartilhada
entre avaliadores desta máquina e o `curl` de um poderia sobrescrever o arquivo entre o `curl` e o
`jq` de outro. O item **F5-C5**, por ser o item alterado desta rodada, foi rodado **exatamente como
está escrito**, inclusive o `/tmp/f5-corpo.json` sem prefixo. A chave continua vindo de `$KEY`
(`catraca-parceiro-local`, lida do README). A aspa quebrada nas linhas com `X-Api-Key:` mascarado
como `***` é o artefato de visor já documentado no `AGENTS.md` e **não** foi registrada como defeito.

## Subida e estado de partida

Subida (prefixo inline, sem `export`), concluída saudável (`app/db/gateway Healthy`):

```
WEB_PORT=8115 GATEWAY_PORTA=8215 DB_PORT=5515 COMPOSE_PROJECT_NAME=catraca-av-f5 ./scripts/up.sh
→ Container catraca-av-f5-db-1 Healthy
  Container catraca-av-f5-gateway-1 Healthy
  Container catraca-av-f5-app-1 Healthy
  seed ok
```

A seed cria só os usuários; rodei o **Caminho manual** do contrato (E1 publicado, lotação 3,
R$ 100,00, com vaga; E_DRAFT rascunho; E_CHEIO publicado, lotação 1, lotado por uma compra da API).
Ids criados:

```
E1=evt_gkdbxr E_DRAFT=evt_64xart E_CHEIO=evt_wt9nf5
```

---

## F5-C1 — Só publicados não cancelados, com `availableSeats` de R05 — **APROVADO**

Comando: `curl -s -o /tmp/avf5-f5-lista.json -w '%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/events"`

Status HTTP: `200`

Corpo completo:

```json
[
  {"id":"evt_gkdbxr","name":"E1 - Jazz no Porão","startsAt":"2027-01-24T20:00:00-03:00","priceCents":10000,"availableSeats":3},
  {"id":"evt_wt9nf5","name":"E_CHEIO - Show Lotado","startsAt":"2027-01-24T20:00:00-03:00","priceCents":2000,"availableSeats":0}
]
```

Conferências:

- Só aparecem `published` não cancelados: E1 e E_CHEIO. O `$E_DRAFT` **não** aparece:
  `jq --arg e evt_64xart 'map(select(.id==$e))'` → `[]`.
- Cada item tem exatamente as cinco chaves esperadas:
  `map(keys)` → `[["availableSeats","id","name","priceCents","startsAt"], …]`.
- Tipos: `id` string, `startsAt` ISO-8601 com offset (`-03:00`), `priceCents` inteiro,
  `availableSeats` inteiro.
- `availableSeats` = R05 (lotação − pendentes − confirmados): E1 lotação 3, sem compras → **3**;
  E_CHEIO lotação 1, 1 compra confirmada → **0**.

---

## F5-C2 — Compra nasce pendente e responde 202 — **APROVADO**

Comando: `POST $API/api/partner/events/$E1/purchases` com `{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}`

Saída real (corpo + status):

```
{"ticketId":"tkt_u5jtnn","code":"N9TQSVB6","status":"pending"}
202
```

- HTTP `202`; corpo com exatamente três campos `["code","status","ticketId"]`; `code` com 8
  caracteres (`N9TQSVB6`). A resposta saiu imediatamente (guardado `$T=tkt_u5jtnn`,
  `$C=N9TQSVB6`), antes da decisão do gateway — confirmado depois pelo próprio status virar
  `confirmed` (F5-C4).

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

- **(1)** prova que o corpo é validado **antes** de resolver o evento: `evt_naoexiste` + corpo
  `{"buyerEmail":"x"}` devolve `422 invalid_request`, não `404`.
- **(2)/(2b)/(2c)** evento inexistente, rascunho e cancelado devolvem o mesmo
  `404 event_not_available`. Como o estado de partida não tem evento cancelado, criei um evento
  temporário dedicado (`E_CANC=evt_zxsmgf`: criado, publicado e cancelado) só para esta prova; ele
  não aparece na listagem por estar cancelado, então não contamina os itens seguintes.
- **(3)** `$E_CHEIO` (lotação 1, cheio) devolve `409 sold_out`.

---

## F5-C4 — Consulta do ingresso; inexistente dá 404 — **APROVADO**

Ingresso comprado **pela API** (`$T`):

```
GET /api/partner/tickets/tkt_u5jtnn  → 200
{"ticketId":"tkt_u5jtnn","code":"N9TQSVB6","eventId":"evt_gkdbxr","status":"confirmed","checkedIn":false}
keys = ["checkedIn","code","eventId","status","ticketId"]
```

Ingresso inexistente:

```
GET /api/partner/tickets/tkt_inexistente  → 404
{"error":"ticket_not_found"}
```

**Canal cruzado ("de qualquer canal").** A página da vitrine só expõe o `code`, não o `tkt_`, então
li o id no banco (evidência de banco é explicitamente admitida pelo `AGENTS.md`): comprei um ingresso
**pela vitrine** num evento temporário (`E_WEB=evt_fqxtu2`), com sessão de participante:

```
POST /eventos/evt_fqxtu2/compras (cartao=4000000000000001)  → 303
select id, codigo, evento_id, status, canal from ingressos where evento_id='evt_fqxtu2';
→ tkt_nffdqy | AHS47HKD | evt_fqxtu2 | confirmed | web
```

Consulta do ingresso da vitrine pela API de parceiros:

```
GET /api/partner/tickets/tkt_nffdqy  → 200
{"ticketId":"tkt_nffdqy","code":"AHS47HKD","eventId":"evt_fqxtu2","status":"confirmed","checkedIn":false}
```

Formato idêntico para os dois canais; `status` no vocabulário, `checkedIn` booleano.

---

## F5-C5 — Sem chave ou chave inválida: 401 nas três rotas — **APROVADO**

> Item alterado nesta rodada: cada chamada tinha de imprimir o **código E o `error` do corpo** (não
> só o código). Rodado exatamente como está escrito.

Saída real (seis pares **código + `error`**):

```
sem chave (events):                     401 unauthorized
chave errada (events):                  401 unauthorized
sem chave (tickets/tkt_u5jtnn):         401 unauthorized
chave errada (tickets/tkt_u5jtnn):      401 unauthorized
sem chave (POST purchases):             401 unauthorized
chave errada (POST purchases):          401 unauthorized
```

As duas `GET` e o `POST`, todos `401` com corpo `{"error":"unauthorized"}`. O `POST` foi chamado com
corpo **válido** (`{"buyerEmail":"x@example.com","cardNumber":"4000000000000001"}`) e apontando para
um evento existente e com vaga, o que prova que o `401` vem **antes de tudo** — não criou ingresso.

**Observação (não é reprovação):** o valor da chave errada no contrato está literalmente gravado como
`chave-...ito` (confirmado com `grep | cat -A` no arquivo; não é mascara de visor). Como esse valor
não é a chave correta, ele cumpre o papel de "chave inválida" e o `401` sai como esperado — o item
fecha. Registro apenas para que a origem do texto fique rastreável.

---

## X06 — Rascunho fora da API; ao publicar, aparece com `availableSeats` — **APROVADO**

Criei com F1 um evento em rascunho (`E_X06=evt_b299bs`, lotação 5, R$ 40,00).

Antes de publicar:

```
GET /api/partner/events | jq --arg e evt_b299bs 'map(select(.id==$e))'
→ []
```

Depois de publicar (`303`):

```
[{"id":"evt_b299bs","name":"X06 - Rascunho","startsAt":"2027-01-27T20:00:00-03:00","priceCents":4000,"availableSeats":5}]
```

Enquanto `draft` o `id` **não** aparece; após publicar aparece na **mesma** chamada com
`availableSeats` = 5 = lotação 5 − 0 pendentes − 0 confirmados (R05).

---

## X07 — Compra pela API consome uma vaga — **APROVADO**

Saída real:

```
ANTES:  2
X07 compra status=202
{"ticketId":"tkt_2zrhd3","code":"7ZDYVQ2C","status":"pending"}
DEPOIS: 1
```

`availableSeats` de E1 caiu exatamente 1 (2 → 1) após a compra pela API — a compra ocupa vaga já na
criação `pending`.

---

## F5-C6 — Compra pela API conta em lotação, painel, check-in e cancelamento — **APROVADO**

Comprei E1 pela API (`202`, `ticketId=tkt_muqhdu`, `code=7392H2GE`, `pending`).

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

**(c) check-in** — aguardei a confirmação (cartão `0001`; confirmou em ~1 s) e passei o `code` na
página de gestão como organizador A:

```
POST /organizador/eventos/evt_gkdbxr/check-in (codigo=7392H2GE)
→ 303, location: /organizador/eventos/evt_gkdbxr?checkin=Entrada+liberada
mensagem na página: "Entrada liberada"
GET /api/partner/tickets/tkt_muqhdu → {"status":"confirmed","checkedIn":true}
painel depois: confirmados=3 pendentes=0 check-ins=1 vagas=0
```

**(d) cancelamento** — cancelei E1 (`303`, `location: …?recado=Evento+cancelado`). Transições dos
três ingressos de E1 (todos `canal=partner`):

```
                ANTES       DEPOIS
tkt_2zrhd3 (X07)     confirmed   → refunded   (checkin=f)
tkt_muqhdu (F5-C6)   confirmed   → refunded   (checkin=t)
tkt_u5jtnn (F5-C2)   confirmed   → refunded   (checkin=f)

select id, status, canal, check_in_em is not null as checkin from ingressos where evento_id='evt_gkdbxr';
→ tkt_2zrhd3 | refunded | partner | f
  tkt_muqhdu | refunded | partner | t
  tkt_u5jtnn | refunded | partner | f
```

E1 saiu da listagem da API (`map(select(.id==$E1))` → `[]`) e uma compra em E1 cancelado devolve
`404 {"error":"event_not_available"}`.

**Comparação "como as da vitrine".** Cancelei também o evento temporário da vitrine e o ingresso
`canal=web` transicionou igual:

```
tkt_nffdqy (canal=web) antes: confirmed  →  depois do cancelamento: refunded
```

Ressalva do próprio contrato: a comprovação plena de "como as da vitrine" no cancelamento exige F7
presente e está no contrato de F7 (X12/X13); aqui se verifica o comportamento do ingresso da API
isoladamente — e ele transicionou igual ao da vitrine (`refunded` no cancelamento, `confirmed` com
`checkedIn` no check-in).

---

## Teste automatizado da feature

```
COMPOSE_PROJECT_NAME=catraca-av-f5 docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes/test_f5_api_parceiros.py
→ ............  [100%]
  12 passed in 6.32s
```

## Resumo

| Item | Veredito |
|---|---|
| F5-C1 — Só publicados com `availableSeats` de R05 | aprovado |
| F5-C2 — Compra responde 202 e nasce `pending` | aprovado |
| F5-C3 — Ordem 422 → 404 → 409 | aprovado |
| F5-C4 — Consulta do ingresso e `ticket_not_found` | aprovado |
| F5-C5 — 401 nas três rotas (seis pares código + `error`) | aprovado |
| F5-C6 — Compra da API conta em lotação, painel, check-in e cancelamento | aprovado |
| X06 (E06) — Rascunho fora da API; aparição ao publicar | aprovado |
| X07 (E07) — Compra da API reduz `availableSeats` | aprovado |

**Itens executados:** 8 de 8. **Aprovados:** 8. **Reprovados:** 0. **Não executados:** nenhum.

Suíte da feature: 12 testes, todos passando. Nenhum item reprovou por tempo, então nenhum item
isolado foi repetido por causa de carga.
