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
- Estado de partida: ver a seção **Estado de partida** abaixo — a seed cria só os usuários, então os
  ids `$E1`/`$E_DRAFT`/`$E_CHEIO` têm de ser criados antes.
- As compras confirmam/recusam conforme o final do cartão (modo padrão do gateway).

## Estado de partida

A **seed cria só os usuários** (organizador A, organizador B e participante) — nenhum evento. Os ids
que este contrato usa (`$E1`, `$E_DRAFT`, `$E_CHEIO`) têm de ser criados antes de rodar os itens. Há
dois caminhos.

**Caminho rápido — o Fluxo do avaliador.** Rodar uma vez, do diretório do repositório:

```bash
WEB=$WEB KEY=$KEY ./scripts/fluxo-do-avaliador.sh
```

Leva ~3 min (tem esperas de 30 e 45 s de propósito) e imprime, no meio da saída, os ids que cria
(`E1 = evt_…`, `E2 = evt_…`, `E3 = evt_…`, `E4 = evt_…`, `E5 = evt_…`, `C1 = …`, `C6 = …`). Ao final
ele deixa **E1** publicado (com três ingressos `confirmed` — o `C1` comprado na vitrine e `T3`/`T4`
comprados pela API — e o `C1` já com check-in), **E3** cancelado, **E4** e **E5** esgotados. Esse
estado serve para ver o produto inteiro, **mas o `E1` do Fluxo termina esgotado** (passo 9): os itens
que compram em `$E1` (F5-C2, F5-C6 e X07) precisam de um `$E1` **com vaga**.

**Caminho manual — exatamente o estado deste contrato.** Cria `$E1` (publicado, lotação 3, R$ 100,00,
com vaga), `$E_DRAFT` (rascunho) e `$E_CHEIO` (publicado, lotação 1, lotado por uma compra da API):

```bash
export WEB=http://localhost:8000
export API=$WEB                 # a API de parceiros vive sob $WEB/api/partner
export KEY=catraca-parceiro-local
JAR=/tmp/catraca-f5-cookA.txt
MES_QUE_VEM=$(date -d "+1 month" +%Y-%m-%dT20:00 2>/dev/null || python3 -c 'import datetime as d; print((d.date.today()+d.timedelta(days=31)).isoformat()+"T20:00")')   # `date -d` é do GNU date; no macOS a data sai do python3

# login do organizador A (dono dos eventos deste contrato)
curl -s -c "$JAR" -o /dev/null -d 'email=ana.organizadora@catraca.dev&senha=organizador123' "$WEB/entrar"

criar() {  # nome  lotacao  preco  -> id do evento no stdout (o Location do 303 traz o id)
  curl -s -b "$JAR" -c "$JAR" -D - -o /dev/null -X POST "$WEB/organizador/eventos" \
    --data-urlencode "nome=$1" --data-urlencode "inicio=$MES_QUE_VEM" \
    --data-urlencode "local=Bar do Zé" --data-urlencode "lotacao=$2" \
    --data-urlencode "preco=$3" \
  | grep -i '^location:' | sed 's#.*/organizador/eventos/##; s/?.*//' | tr -d '\r'
}

# O `$E1` nasce com lotação 3 porque TRÊS itens compram nele — F5-C2, F5-C6 e X07. Com 2 vagas
# o terceiro receberia 409 e o contrato não fecharia na ordem escrita.
E1=$(criar "E1 - Jazz no Porão" 3 "100,00")        # publicado, com vaga
curl -s -b "$JAR" -o /dev/null -X POST "$WEB/organizador/eventos/$E1/publicar"

E_DRAFT=$(criar "E_DRAFT - Ensaio" 5 "50,00")      # fica em rascunho (não publicar)

E_CHEIO=$(criar "E_CHEIO - Show Lotado" 1 "20,00") # publicado, sem vaga
curl -s -b "$JAR" -o /dev/null -X POST "$WEB/organizador/eventos/$E_CHEIO/publicar"
curl -s -o /dev/null -X POST "$API/api/partner/events/$E_CHEIO/purchases" \
  -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"buyerEmail":"cheio@example.com","cardNumber":"4000000000000001"}'

echo "E1=$E1 E_DRAFT=$E_DRAFT E_CHEIO=$E_CHEIO"
```

**A ordem dos itens que tocam o `$E1`.** O F5-C6(d) **cancela** o `$E1`, e o X07 ainda precisa dele
publicado e com vaga. A ordem é: `F5-C1 → F5-C2 → F5-C3 → F5-C4 → F5-C5 → X06 → X07 → F5-C6` — só o
F5-C6 roda depois do cancelamento, porque é ele que cancela. Com o `$E1` de lotação 3, as três compras
(F5-C2, F5-C6 e X07) cabem.

**Sobre a chave nos comandos deste contrato.** Os comandos usam a variável `$KEY`, definida acima — o
arquivo está correto. Algumas ferramentas de leitura desta máquina mascaram o valor de um cabeçalho
`X-Api-Key:` e o exibem como `***`, deixando a aspa da linha parecendo quebrada: é artefato do visor,
não do contrato. Use `$KEY`; não substitua o texto por outro valor.

Os `$T`/`$C` de F5-C2 saem da própria resposta do `POST …/purchases` (o `ticketId` e o `code`).

## Itens verificáveis

### F5-C1 — Só publicados não cancelados, com `availableSeats` de R05
- **Comando / efeito observável:**
  ```
  curl -s -o /tmp/f5-lista.json -w '%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/events"
  jq -c '.[]' /tmp/f5-lista.json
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
  curl -s -o /tmp/f5-ticket.json -w '%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T"
  jq . /tmp/f5-ticket.json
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
  # as duas GET (a listagem e a consulta do ingresso)
  # Cada chamada imprime o CÓDIGO e o `error` do corpo: a promessa da rota são os dois juntos, e um
  # `-o /dev/null` sozinho deixaria o corpo do 401 sem ser observado.
  sem_chave() { curl -s -o /tmp/f5-corpo.json -w '%{http_code} ' "$1"; jq -r '.error' /tmp/f5-corpo.json; }
  com_chave_errada() { curl -s -o /tmp/f5-corpo.json -w '%{http_code} ' -H 'X-Api-Key: chave-errada-de-proposito' "$1"; jq -r '.error' /tmp/f5-corpo.json; }
  # as duas GET (a listagem e a consulta do ingresso)
  for u in "events" "tickets/$T"; do
    echo -n "sem chave ($u): "; sem_chave "$API/api/partner/$u"                  # 401 unauthorized
    echo -n "chave errada ($u): "; com_chave_errada "$API/api/partner/$u"        # 401 unauthorized
  done
  # o POST da compra — a rota é POST: chamá-la com GET devolve 405, não 401
  echo -n "sem chave (POST purchases): "
  curl -s -o /tmp/f5-corpo.json -w '%{http_code} ' -X POST "$API/api/partner/events/$E1/purchases" \
    -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x@example.com","cardNumber":"4000000000000001"}'
  jq -r '.error' /tmp/f5-corpo.json
  echo -n "chave errada (POST purchases): "
  curl -s -o /tmp/f5-corpo.json -w '%{http_code} ' -X POST "$API/api/partner/events/$E1/purchases" \
    -H 'X-Api-Key: chave-errada-de-proposito' -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x@example.com","cardNumber":"4000000000000001"}'
  jq -r '.error' /tmp/f5-corpo.json
  ```
- **Esperado:** as seis chamadas respondem `401` com corpo `{"error":"unauthorized"}` (as `GET` e o
  `POST`; para o `POST`, enviar também um corpo válido para provar que o 401 vem antes de tudo).
- **Evidência a arquivar:** a saída do laço com os seis pares **código + `error`** — é o par que o
  contrato fixo promete, e não só o código.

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
  echo -n "ANTES:  "; curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" \
    | jq -c --arg e "$E1" 'map(select(.id==$e)) | .[0].availableSeats'
  # comprar E1 pela API (202) e listar de novo
  curl -s -o /dev/null -X POST "$API/api/partner/events/$E1/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x07@example.com","cardNumber":"4000000000000001"}'
  echo -n "DEPOIS: "; curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" \
    | jq -c --arg e "$E1" 'map(select(.id==$e)) | .[0].availableSeats'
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
