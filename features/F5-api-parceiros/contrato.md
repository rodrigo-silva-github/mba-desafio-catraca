# Contrato — F5 API de parceiros

**Onda:** 3
**Provê:** as três rotas REST de contrato fixo sob `/api/partner` com autenticação por `X-Api-Key` e
a ordem de validação de erros.
**Consome:** F1 (listagem de eventos publicados e leitura do evento) e F4 (`abrir_compra` e
`vagas_disponiveis`).
**Relações cobertas:** E06 (F1→F5, critério X06), E07 (F4→F5, critério X07).

## Pré-requisitos de ambiente

- Subida: `./scripts/up.sh` (sobe o produto com a seed carregada, sem passo extra). Derrubar:
  `./scripts/down.sh`. Gates: `./scripts/gates.sh`.
- Endereços: `$WEB=http://localhost:8000` (produto) e `$API=http://localhost:8000` (API de parceiros,
  mesmo host, sob `/api/partner`).
- Chave de parceiro: `$KEY` = valor de `X-Api-Key` documentado no README.
- Estado de partida para os itens: um evento **E1** publicado, não cancelado, lotação ≥ 2, R$ 100,00,
  data no futuro; o seu `id` em `$E1`. Um evento **E_DRAFT** em rascunho e um **E_CHEIO** sem vaga
  disponível. As compras confirmam/recusam conforme o final do cartão (modo padrão do gateway).

## Itens verificáveis

### F5-C1 — Só publicados não cancelados, com `availableSeats` de R05
- **Comando / efeito observável:**
  ```
  curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c '.[]'
  ```
- **Esperado:** HTTP `200`; array JSON em que só aparecem eventos `published` e não `cancelled`. Cada
  item tem exatamente `id` (string), `name`, `startsAt` (ISO-8601 com offset), `priceCents` (inteiro)
  e `availableSeats` (inteiro) igual a `vagas_disponiveis` de R05 (lotação − pendentes − confirmados).
  `$E_DRAFT` e qualquer cancelado **não** aparecem.
- **Evidência a arquivar:** o status HTTP e o corpo JSON completo.

### F5-C2 — Compra nasce pendente e responde 202
- **Comando / efeito observável:**
  ```
  curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E1/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'
  ```
- **Esperado:** HTTP `202`; corpo `{"ticketId":"tkt_…","code":"XXXXXXXX","status":"pending"}` — três
  campos, `code` com 8 caracteres. A resposta sai **antes** da decisão do gateway.
- **Evidência a arquivar:** o JSON e o `ticketId`/`code` (guardar como `$T`, `$C`).

### F5-C3 — Ordem de validação: 422 → 404 → 409
- **Comando / efeito observável:**
  ```
  # (1) corpo inválido → 422 (mesmo apontando para evento inexistente: a ordem manda)
  curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/evt_naoexiste/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' -d '{"buyerEmail":"x"}'
  # (2) evento inexistente (ou rascunho, ou cancelado) → 404
  curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/evt_naoexiste/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'
  # (3) evento sem vaga → 409
  curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E_CHEIO/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'
  ```
- **Esperado:** (1) `422 {"error":"invalid_request"}`; (2) `404 {"error":"event_not_available"}`;
  (3) `409 {"error":"sold_out"}`. O caso (1) prova que o corpo é validado **antes** de resolver o
  evento. Repetir (2) com `$E_DRAFT` e com um evento cancelado dá o mesmo `404`.
- **Evidência a arquivar:** os três pares status+corpo, na ordem.

### F5-C4 — Consulta do ingresso; inexistente dá 404
- **Comando / efeito observável:**
  ```
  curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T" | jq .
  curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/tickets/tkt_inexistente"
  ```
- **Esperado:** primeiro: `200 {ticketId, code, eventId, status, checkedIn}` com `status` no
  vocabulário (`pending`/`confirmed`/`declined`/`cancelled`/`refunded`) e `checkedIn` booleano;
  **de qualquer canal** — comprovar com um ingresso comprado pela vitrine e um comprado pela API.
  Segundo: `404 {"error":"ticket_not_found"}`.
- **Evidência a arquivar:** os dois JSONs; anotar que um dos tickets veio da vitrine.

### F5-C5 — Sem chave ou chave inválida: 401 nas três rotas
- **Comando / efeito observável:**
  ```
  for u in "events" "events/$E1/purchases" "tickets/$T"; do
    echo -n "sem chave: "; curl -s -o /dev/null -w '%{http_code}\n' "$API/api/partner/$u"
    echo -n "chave errada: "; curl -s -w ' %{http_code}\n' -H 'X-Api-Key: errada' "$API/api/partner/$u"
  done
  ```
- **Esperado:** as seis chamadas respondem `401` com corpo `{"error":"unauthorized"}` (as `GET` e o
  `POST`; para o `POST`, enviar também um corpo válido para provar que o 401 vem antes de tudo).
- **Evidência a arquivar:** a saída do laço com os seis códigos.

### F5-C6 — Compra pela API conta em lotação, painel, check-in e cancelamento
- **Comando / efeito observável:** comprar E1 pela API; em seguida: (a) `GET /api/partner/events`
  mostra `availableSeats` uma unidade menor; (b) o painel de E1 mostra Pendentes +1; (c) o `code`
  devolvido passa no check-in da página de gestão depois de confirmado; (d) ao cancelar E1, esse
  ingresso é transicionado como os da vitrine.
- **Esperado:** o ingresso da API comporta-se exatamente como um da vitrine em todos os quatro pontos.
- **Evidência a arquivar:** o `availableSeats` antes/depois, o número de Pendentes, a mensagem do
  check-in e o status final após o cancelamento.

### X06 — Rascunho fora da API; ao publicar, aparece com `availableSeats`
> Cross-feature da aresta E06 (F1→F5). **Pressupõe F1 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:** criar com F1 um evento em `draft`; rodar `GET /api/partner/events`
  e conferir; publicá-lo; rodar de novo.
- **Esperado:** enquanto `draft`, o `id` **não** aparece; após publicar, aparece na **mesma** chamada
  com `availableSeats` igual à lotação − pendentes − confirmados (R05).
- **Evidência a arquivar:** as duas listagens (antes e depois de publicar).

### X07 — Compra pela API consome uma vaga
> Cross-feature da aresta E07 (F4→F5). **Pressupõe F4 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:**
  ```
  jq -c "map(select(.id==\"$E1\")) | .[0].availableSeats" <(...)   # ou: filtrar a saída de GET events
  # comprar E1 pela API e listar de novo
  ```
- **Esperado:** `availableSeats` de E1 cai exatamente 1 depois da compra pela API (a compra ocupa
  vaga já na criação `pending`).
- **Evidência a arquivar:** `availableSeats` antes e depois.

## Mapa critério → item

| Critério (PRD) | Item do contrato |
|---|---|
| F5-C1 | F5-C1 — Só publicados com `availableSeats` |
| F5-C2 | F5-C2 — Compra 202 pendente |
| F5-C3 | F5-C3 — Ordem 422→404→409 |
| F5-C4 | F5-C4 — Consulta e 404 ticket_not_found |
| F5-C5 | F5-C5 — 401 nas três rotas |
| F5-C6 | F5-C6 — Compra API conta em todo lugar |
| X06 (E06) | X06 — Rascunho fora da API e aparição ao publicar |
| X07 (E07) | X07 — Compra API reduz `availableSeats` |

## Itens não verificáveis com comando

- **F5-C6 (d): "como as da vitrine"** no cancelamento só é integralmente comprovado no fim do Fluxo
  do avaliador, com F7 presente; aqui se verifica o comportamento do ingresso da API isoladamente. A
  verificação cross-feature plena está no contrato de F7 (X12/X13) e de F8.
- **A garantia de R07 sob concorrência** para compras pela API não é medida por este contrato (é
  feita por F4-C4, no contrato de F4, com a rajada de 30 compras).
