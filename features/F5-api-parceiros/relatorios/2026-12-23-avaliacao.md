# Relatório de avaliação — F5 (API de parceiros)

- **Data:** 2026-12-23
- **Commit avaliado:** bc070c9e3aca6cb515280645454c21471c27b194
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F5-api-parceiros/contrato.md
- **Ambiente:** worktree .worktrees/avaliacao-f5, projeto compose catraca-aval-f5, produto em http://localhost:8355 (gateway simulado em http://localhost:8455, modo padrão/normal)

## Resumo

**8 itens avaliados, 8 aprovados, 0 reprovados.** A F5 cumpre o contrato fixo do brief: campos, status
HTTP, códigos de erro e a ordem de validação `401 → 422 → 404 → 409` estão todos corretos, e o
`checkedIn` reflete um check-in real. A suíte da feature passa (12/12) e a suíte inteira passa
(148/148). O que mais importa negativamente **não está no produto, e sim no próprio contrato**:
os comandos do contrato não rodam como estão escritos (a chave foi redigida para `***`, deixando
aspas desbalanceadas) e dois deles estão estruturalmente quebrados — o de F5-C5 testa `GET` numa rota
`POST` (devolve `405`, não `401`) e o de F5-C1 canaliza o código HTTP para dentro do `jq '.[]'`, que
aborta com erro. Detalhes na seção de achados.

## Item a item

### F5-C1 — Só publicados não cancelados, com `availableSeats` de R05
- **Veredito:** aprovado
- **Comando/efeito:** `curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/events"`
  (o comando do contrato traz `X-Api-Key: ***` e aspas desbalanceadas — ver achado A1; substituí pela
  chave do README, `catraca-parceiro-local`).
- **Evidência:**
```
$ curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/events"
[{"id":"evt_49cku8","name":"Jazz no Porao","startsAt":"2027-01-15T21:00:00-03:00","priceCents":10000,"availableSeats":2},{"id":"evt_ggjw86","name":"Show Lotado","startsAt":"2027-03-05T22:00:00-03:00","priceCents":2000,"availableSeats":0}]
200

$ curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c '.[] | keys'
["availableSeats","id","name","priceCents","startsAt"]
["availableSeats","id","name","priceCents","startsAt"]
```
`200`; array no topo; cada item tem **exatamente** as cinco chaves; `startsAt` em ISO-8601 com offset
(`-03:00`); `priceCents` e `availableSeats` inteiros; `availableSeats` de `evt_49cku8` = 2 = lotação (R05).
O evento em rascunho (`evt_uhsqvm`, E_DRAFT) **não** aparece.

### F5-C2 — Compra nasce pendente e responde 202
- **Veredito:** aprovado
- **Comando/efeito:** `curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E1/purchases" -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'`
- **Evidência:**
```
{"ticketId":"tkt_mvx2st","code":"23QGMCCN","status":"pending"}
202
```
`$T = tkt_mvx2st`, `$C = 23QGMCCN` (8 caracteres). A resposta é **anterior** à decisão do gateway:
medindo o tempo de uma compra equivalente (`tkt_ncgcd4`), o `202` voltou em **`time_total=0.014s`**,
enquanto o gateway (final `0001`) responde em 2–5 s.

### F5-C3 — Ordem de validação: 422 → 404 → 409
- **Veredito:** aprovado
- **Comando/efeito:** os três comandos do contrato, na ordem, com `$KEY` substituído.
- **Evidência:**
```
=== (1) corpo invalido em evento INEXISTENTE -> 422 ===
{"error":"invalid_request"}
422
=== (2) evento INEXISTENTE com corpo valido -> 404 ===
{"error":"event_not_available"}
404
=== (3) evento sem vaga (E_CHEIO) -> 409 ===
{"error":"sold_out"}
409
```
O caso (1) prova que o corpo é validado **antes** de resolver o evento. Repetindo (2) com o evento em
rascunho e com um evento cancelado, o resultado é o mesmo `404`:
```
=== (extra) evento em RASCUNHO com corpo valido -> 404 ===
{"error":"event_not_available"}
404
=== (extra) compra em E1 CANCELADO com corpo valido -> 404 ===
{"error":"event_not_available"}
404
```
Os três casos de `invalid_request` também conferem:
```
campo faltando (so cardNumber): {"error":"invalid_request"} 422
e-mail malformado: {"error":"invalid_request"} 422
cartao sem 16 digitos (123): {"error":"invalid_request"} 422
```

### F5-C4 — Consulta do ingresso; inexistente dá 404
- **Veredito:** aprovado
- **Comando/efeito:** `curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T"` e o mesmo para `tkt_inexistente`; mais um ingresso comprado pela **vitrine**.
- **Evidência:**
```
=== (1) ticket da API ($T = tkt_mvx2st) ===
{"ticketId":"tkt_mvx2st","code":"23QGMCCN","eventId":"evt_49cku8","status":"confirmed","checkedIn":false}
200
=== (2) ticket comprado pela VITRINE (tkt_qeuuh2) ===
{"ticketId":"tkt_qeuuh2","code":"6FPEY2EP","eventId":"evt_vq2yhu","status":"confirmed","checkedIn":false}
200
=== (3) ticket inexistente -> 404 ===
{"error":"ticket_not_found"}
404
```
`status` no vocabulário do brief, `checkedIn` booleano, e a rota responde **de qualquer canal**
(comprovei com um ingresso comprado pela vitrine: `tkt_qeuuh2`, `canal = web` no banco).

### F5-C5 — Sem chave ou chave inválida: 401 nas três rotas
- **Veredito:** aprovado (com ressalva: o **comando do contrato está defeituoso** — ver achado A2)
- **Comando/efeito:** o laço do contrato, com `$KEY`/`$T` substituídos e a chave errada `chave-errada`.
- **Evidência:**
```
=== laço do contrato COMO ESCRITO (com substituições) ===
sem chave: 401
chave errada: {"error":"unauthorized"} 401
sem chave: 405
chave errada: {"detail":"Method Not Allowed"} 405
sem chave: 401
chave errada: {"error":"unauthorized"} 401
```
A 2ª linha do laço devolve **`405`**, não `401`: o laço chama a rota de compra com `GET` (falta o
`-X POST`), e `GET /api/partner/events/{id}/purchases` não existe. Chamando a rota **como ela é** (POST)
com um corpo válido, o `401` aparece e prova que a chave roda antes do corpo:
```
=== POST com corpo VALIDO: prova que 401 vem antes do corpo ===
POST sem chave + corpo valido: {"error":"unauthorized"} 401
POST chave errada + corpo valido: {"error":"unauthorized"} 401
GET events sem chave (corpo): {"error":"unauthorized"} 401
```
As **três** rotas respondem `401 {"error":"unauthorized"}` sem chave e com chave errada. O defeito é do
comando do contrato, não do produto.

### F5-C6 — Compra pela API conta em lotação, painel, check-in e cancelamento
- **Veredito:** aprovado
- **Comando/efeito:** comprar E1 pela API e observar os quatro pontos.
- **Evidência:**
```
=== (a) availableSeats de E1 ANTES ===
{"id":"evt_49cku8","availableSeats":1}
=== comprar E1 pela API (final 0001) ===
{"ticketId":"tkt_ncgcd4","code":"Z6UQCB68","status":"pending"}
202  time_total=0.014s
=== (a) availableSeats de E1 DEPOIS ===
{"id":"evt_49cku8","availableSeats":0}
=== (b) painel de E1 imediatamente apos a compra ===
<dt>Confirmados</dt> 1
<dt>Pendentes</dt> 1
<dt>Check-ins</dt> 0
<dt>Vagas disponíveis</dt> 0
<dt>Receita</dt> R$ 100,00
<dt>Estornados</dt> 0
```
Pendentes vai a 1 (+1). Depois da confirmação e do check-in:
```
=== (c) ticket da API apos confirmacao ===
{"ticketId":"tkt_ncgcd4","code":"Z6UQCB68","eventId":"evt_49cku8","status":"confirmed","checkedIn":false}
=== (c) check-in do codigo Z6UQCB68 na pagina de gestao de E1 ===
check-in: 303 -> .../organizador/eventos/evt_49cku8?checkin=Entrada+liberada
=== ticket apos check-in ===
{"ticketId":"tkt_ncgcd4","code":"Z6UQCB68","eventId":"evt_49cku8","status":"confirmed","checkedIn":true}
=== painel apos check-in ===
<dt>Confirmados</dt> 2
<dt>Pendentes</dt> 0
<dt>Check-ins</dt> 1
```
O `code` devolvido pela API (`Z6UQCB68`) passa no check-in da página de gestão com a mensagem
`Entrada liberada`, e `checkedIn` vira `true`. Depois de cancelar E1:
```
--- ticket da API tkt_ncgcd4 (era confirmed) ---
{"ticketId":"tkt_ncgcd4","code":"Z6UQCB68","eventId":"evt_49cku8","status":"refunded","checkedIn":true}
--- ticket da API tkt_mvx2st (era confirmed) ---
{"ticketId":"tkt_mvx2st","code":"23QGMCCN","eventId":"evt_49cku8","status":"refunded","checkedIn":false}
--- ticket da VITRINE de outro evento tkt_qeuuh2 (controle) ---
{"ticketId":"tkt_qeuuh2","code":"6FPEY2EP","eventId":"evt_vq2yhu","status":"confirmed","checkedIn":false}
--- E1 ainda aparece na listagem? ---
["evt_ggjw86","evt_vq2yhu","evt_u6s7q2"]
```
Os ingressos da API do evento cancelado viram `refunded` (como manda R11), e E1 some da listagem.

### X06 — Rascunho fora da API; ao publicar, aparece com `availableSeats`
- **Veredito:** aprovado
- **Comando/efeito:** criar evento em `draft` (F1), listar, publicar, listar de novo.
- **Evidência:**
```
=== X06 id=evt_u6s7q2 (lot 4, R$40) ===
--- listagem ANTES de publicar ---
["evt_49cku8","evt_ggjw86","evt_vq2yhu"]
--- publicar: 303 ---
--- listagem DEPOIS de publicar ---
{"id":"evt_u6s7q2","name":"X06 Rascunho","startsAt":"2027-05-01T20:00:00-03:00","priceCents":4000,"availableSeats":4}
```
Enquanto `draft`, o `id` não aparece; após publicar, aparece na mesma chamada com `availableSeats`
igual à lotação (4 = 4 − 0 pendentes − 0 confirmados).

### X07 — Compra pela API consome uma vaga
- **Veredito:** aprovado
- **Comando/efeito:** `availableSeats` de E1 antes e depois de uma compra pela API.
- **Evidência:**
```
ANTES:  {"id":"evt_49cku8","availableSeats":1}
comprar E1 pela API (tkt_ncgcd4, 202)
DEPOIS: {"id":"evt_49cku8","availableSeats":0}
```
Cai exatamente 1 (a compra ocupa a vaga já na criação `pending`). Confirmado também na primeira
compra do contrato (C2): E1 estava em 2 e passou a 1.

## Itens não verificáveis por comando

- **F5-C6 (d) "como as da vitrine" no cancelamento.** O contrato avisa que isso só se comprova por
  completo no fim do Fluxo do avaliador, com F7 presente. Aqui verifiquei o ingresso da API
  isoladamente: os dois ingressos de E1 (canal `partner`) viraram `refunded` ao cancelar o evento, e um
  ingresso comprado pela vitrine de **outro** evento (`tkt_qeuuh2`) permaneceu `confirmed` como controle.
  **Não** consegui a comparação "mesmo evento, um da vitrine e um da API", porque E1 (lotação 2) foi
  preenchido por dois ingressos da API antes de eu conseguir comprar um pela vitrine nele — a
  comparação direta vitrine×API no mesmo evento fica para o contrato de F7 (X12/X13).
- **R07 sob concorrência para compras pela API.** O contrato diz explicitamente que não é medido aqui
  (é F4-C4, com a rajada de 30 compras). Rodei a suíte inteira, que inclui o teste de concorrência
  (30 compras simultâneas) — passou.

## Achados fora do contrato

**A1 — Os comandos do contrato não rodam como estão escritos (chave redigida).** Todos os comandos
trazem `-H "X-Api-Key: *** "` (a chave real foi mascarada para `***` quando o documento foi salvo), e a
máscara consumiu a aspa de fechamento, deixando a linha desbalanceada. Exemplo, literal do contrato:

```
curl -s -w '\n%{http_code}\n' -H "X-Api-Key: *** "$API/api/partner/events" | jq -c '.[]'
```

Isso não é executável: o valor do cabeçalho fica `X-Api-Key: *** ` e `$API/api/partner/events` vira um
argumento solto. O mesmo acontece em todos os itens (C2–C5) e também no exemplo do README e no próprio
brief. Para rodar, substituí `***` pela chave do README (`catraca-parceiro-local`). **Recomendação:**
escrever os comandos com `$KEY` (como o README já faz no `export KEY=...`) e nunca com o valor literal,
para a redação automática não corromper o comando.

**A2 — O comando de F5-C5 testa `GET` numa rota `POST`.** O laço do contrato é:

```
for u in "events" "events/$E1/purchases" "tickets/$T"; do
  echo -n "sem chave: "; curl -s -o /dev/null -w '%{http_code}\n' "$API/api/partner/$u"
  ...
done
```

Sem `-X POST`, a rota de compra é chamada com `GET` e responde **`405 Method Not Allowed`** — não o
`401` que o contrato espera ("as seis chamadas respondem 401"). O produto está certo; o comando é que
não exercita a rota de compra como ela é. **Recomendação:** separar a linha do `POST` e usar
`-X POST ... -d '...'`.

**A3 — O comando de F5-C1 canaliza o código HTTP para dentro do `jq '.[]'`.** O comando é
`curl -s -w '\n%{http_code}\n' ... | jq -c '.[]'`: o `-w` escreve `200` no mesmo fluxo que o corpo, e
`jq '.[]'` tenta iterar sobre o número `200` e aborta. Reprodução isolada:

```
$ printf '[{"a":1}]\n200\n' | jq -c '.[]'
jq: error (at <stdin>:2): Cannot iterate over number (200)
exit=5
```

Ou seja, o comando do contrato **falha** (o corpo até aparece, mas o `jq` termina com erro). Para
obter o `200` e o `jq` limpos é preciso separar: ou dois `curl` (um para o status, um para o corpo),
ou capturar o status em arquivo. O de F5-C4 (`... | jq .`) não aborta, mas mistura o `200` na saída.
**Recomendação:** não misturar `-w '%{http_code}'` com um pipe para `jq` no mesmo comando.

**A4 — O "Estado de partida" do contrato não é criado por nenhum passo.** O contrato pressupõe E1
publicado (lotação ≥ 2, R$100), E_DRAFT e E_CHEIO, mas a seed só cria os **usuários** (dois
organizadores e um participante) — nenhum evento. Como avaliador, tive de montar esse estado à mão
(login do organizador A, criação e publicação dos eventos pela interface, e enchimento de E_CHEIO com
uma compra pela API). Não é defeito do produto (o brief só exige que a seed crie as contas), mas o
contrato deveria trazer os comandos que criam esse estado, senão cada avaliador o monta de um jeito.
IDs que usei: E1=`evt_49cku8`, E_DRAFT=`evt_uhsqvm`, E_CHEIO=`evt_ggjw86`.

**A5 — `checkedIn` sobrevive ao cancelamento.** Ao cancelar E1, o ingresso `tkt_ncgcd4` ficou
`status: refunded` mas `checkedIn: true`. É coerente com o brief (check-in "não é status", é campo à
parte) e R11 não manda limpar o campo — não é defeito, é só um comportamento que vale registrar, já
que a consulta do ingresso passa a mostrar um estornado "com check-in".

**A6 — Evidência adicional: suítes automatizadas.** Não é item do contrato, mas compõe o quadro:
```
$ docker compose --profile testes run --rm testes pytest -q /testes/test_f5_api_parceiros.py
............                                                             [100%]
12 passed in 7.17s

$ docker compose --profile testes run --rm testes pytest -q /testes
........................................................................ [ 48%]
........................................................................ [ 97%]
....                                                                     [100%]
148 passed in 152.74s (0:02:32)
```
