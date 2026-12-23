# Onda 3 (F5, F6) — evidências cruas

Data: 2026-12-23 · commit avaliado no momento da coleta: `8fd7f6b` (merge da PR #8)

## 1. A onda foi provadamente paralela

```
$ git log --format='%h %ad %s' --date=iso cb62323..feat/F5-api-parceiros
bce5d2d 2026-12-23 21:04:44 +0000 test(F5): cobre o contrato fixo por HTTP (F5-C1..C6, X06, X07)
4fe57a4 2026-12-23 21:04:44 +0000 fix(F5): guarda e envia só o final do cartão ao gateway, como na vitrine
af2c09a 2026-12-23 21:00:47 +0000 feat(F5): implementa listagem, compra e consulta de ingresso do contrato fixo
7c24bdc 2026-12-23 21:00:16 +0000 feat(F5): exige X-Api-Key nas três rotas da API de parceiros

$ git log --format='%h %ad %s' --date=iso cb62323..feat/F6-checkin
e80cb34 2026-12-23 21:07:17 +0000 test(F6): garante que o redirect do check-in é uma URL válida (sem espaço literal)
08ad491 2026-12-23 21:07:17 +0000 docs(F6): registra que o parâmetro checkin precisa manter a URL válida
26d40d8 2026-12-23 21:00:34 +0000 test(F6): cobre as cinco mensagens de R10, a ordem e as arestas X08/X09/X10
f63261b 2026-12-23 21:00:02 +0000 feat(F6): implementa a lista ordenada de R10 em registrar_check_in
```

| PR | primeiro commit | último commit |
|---|---|---|
| #6 (F5) | 21:00:16 | 21:04:44 |
| #7 (F6) | 21:00:02 | 21:07:17 |

Cada primeiro é anterior ao último do outro. Os dois correram ao mesmo tempo, em
worktrees e projetos de compose separados.

## 2. O contrato fixo da API, exercitado por curl

```
$ curl -s -i $API/events | head -1                                     # sem chave
HTTP/1.1 401 Unauthorized                    {"error":"unauthorized"}

$ curl -s -H 'X-Api-Key: $KEY' $API/events
[{"id":"evt_xcc3p6","name":"Jazz no Porão","startsAt":"2027-01-22T21:00:00-03:00","priceCents":10000,"availableSeats":2}]

$ curl -s -H 'X-Api-Key: $KEY' -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}' \
    $API/events/evt_xcc3p6/purchases
{"ticketId":"tkt_dchp54","code":"GCC8BQ8Q","status":"pending"}          # 202

$ curl -s -H 'X-Api-Key: $KEY' $API/tickets/tkt_dchp54
{"ticketId":"tkt_dchp54","code":"GCC8BQ8Q","eventId":"evt_xcc3p6","status":"confirmed","checkedIn":false}

$ curl -s -H 'X-Api-Key: $KEY' $API/tickets/tkt_inexistente
{"error":"ticket_not_found"}                                           # 404

# a ordem importa: corpo inválido apontando para evento INEXISTENTE ainda é 422
$ ... -d '{"buyerEmail":"nao-e-email"}' $API/events/evt_inexistente/purchases
{"error":"invalid_request"}                                            # 422
```

## 3. Três defeitos de teste que só apareceram com a onda 3 na main

Rodando a suíte três vezes seguidas na main: `1 failed`, `1 failed`, `2 failed`. Nenhum
era regressão de produto — os três eram testes afirmando o que o produto não promete.

### 3.1 O flake de espera (`test_f3_pagamentos.py::test_x05`)

Esperava a confirmação com `limite=5.0`, e no modo **padrão** o gateway sorteia o atraso
entre 2 s e 5 s para o final `0001` — o limite era exatamente o pior caso. Passou a 15 s.

### 3.2 O flake de relógio (`test_f1_eventos.py::test_listar_do_organizador_mais_recentes_primeiro`)

Medição no banco do projeto:

```
$ docker compose exec -T db psql -U catraca -d catraca -qAt \
    -c "create temp table probe (n serial, ts timestamptz default now())" \
    -c "insert into probe default values" -c "insert into probe default values" \
    -c "insert into probe default values" -c "insert into probe default values" \
    -c "insert into probe default values" \
    -c "select n, ts, (ts = lag(ts) over (order by n)) from probe"
1 2026-12-23 21:10:59.478506+00 f
2 2026-12-23 21:10:59.479506+00 f
3 2026-12-23 21:10:59.479506+00 t
4 2026-12-23 21:10:59.479506+00 t
5 2026-12-23 21:10:59.479506+00 t

$ ... -c "begin; insert into probe select from generate_series(1,50); commit" \
      -c "select count(distinct ts) from probe"
1        -- 50 linhas, um instante só
```

`now()` é o instante de início da transação, com resolução de milissegundo: em autocommit
3 de 4 inserts seguidos empatam; dentro de uma transação, empatam todos. No empate a
ordem cai no desempate por `id`, que é aleatório. O teste passou a fixar os instantes e a
verificar a ordem. Depois: 8 execuções seguidas, 8 passes.

### 3.3 A asserção sobre o encoding (`test_f4_vagas_e_compra.py::test_x09`)

Afirmava que o cabeçalho `Location` continha o **espaço literal** `"Entrada liberada"` —
e a asserção vizinha exigia `%C3%A1`. Nenhuma URI válida tem espaço literal, e forçar um
no cabeçalho faz o `curl -L` truncar a URL, o que faria a página mostrar `Entrada` e
quebraria o contrato de F6. O teste passou a decodificar a query string.

Este defeito foi apontado pelo **próprio agente de F6**, que se recusou a satisfazê-lo por
achar que quebraria R10 — e estava certo.

## 4. A suíte na main depois da correção

```
$ docker compose --profile testes run --rm testes pytest -q /testes      (2 rodadas)
122 passed, 3 skipped in 102.57s
122 passed, 3 skipped in 113.23s

$ docker compose --profile testes run --rm testes ruff check /srv/app/catraca
All checks passed!

$ pytest -q /testes/test_concorrencia.py                                (2 rodadas)
1 passed
1 passed
```

Os 3 `skipped` são exatamente as arestas que esperam a onda 4:

```
SKIPPED test_f3_pagamentos.py:363        depende de F7 (cancelamento): HTTP 501
SKIPPED test_f4_vagas_e_compra.py:65     depende de F7 (cancelamento): HTTP 501
SKIPPED test_f4_vagas_e_compra.py:508    depende de F8 (painel)
```
