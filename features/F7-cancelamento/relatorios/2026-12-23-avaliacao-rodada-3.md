# Relatório de avaliação — F7 (Cancelamento do evento) — rodada 3

- **Data:** 2026-12-23 (23:46 UTC)
- **Commit avaliado:** `618c5461f9d7d528126ebc241c06d8a6d50d5bad`
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F7-cancelamento/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f7`, projeto compose `catraca-av7`, produto em
  `http://localhost:8117` (gateway simulado em `http://localhost:8217`, `GATEWAY_SPEED=normal` —
  atrasos do brief: rápidos 2–5 s, lentos 30–40 s).
- **Contexto de gates (rodados pelo coordenador, não por mim):** os gates do projeto (lint +
  suíte completa) foram executados pelo coordenador **neste mesmo commit** — lint limpo,
  **151 testes** passaram. Este relatório **não** rodou `./scripts/gates.sh` (oito avaliadores
  simultâneos derrubariam a máquina); rodou só a suíte da feature (abaixo).

## Resumo

Os **9 itens** do contrato foram executados na ordem e **todos aprovados** (F7-C1, F7-C2, F7-C3,
F7-C4, X11, X12, X13, X14, X17). O ponto crítico — a corrida da resposta tardia do gateway
(R11/X13) — foi provado com **os dois cartões lentos**: uma compra `…0003` (que o gateway
**aprova**) e uma `…0004` (que o gateway **recusa**), feitas **antes** do cancelamento e
respondidas **depois** dele; nos dois casos o ingresso permaneceu `cancelled`, e o `entregue:true`
do gateway prova que a resposta **chegou** ao produto. A suíte da feature passou (**9 testes**).
Não encontrei defeito de produto nem aresta nova do contrato: o contrato desta rodada já está
internamente consistente (o item X13 agora separa corretamente T5=`…0003` (aprova) e T5b=`…0004`
(recusa), e o comando de editar manda o formulário completo).

## Item a item

### F7-C1 — Cancelar tira da vitrine e da API; compra posterior dá `404 event_not_available`

- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos/$E3/cancelar`; listagem da API filtrada; `grep`
  do nome na vitrine; `POST /api/partner/events/$E3/purchases`.
- **Evidência:**
```
--- F7-C1: POST /organizador/eventos/evt_jta6rh/cancelar ---
HTTP/1.1 303 See Other
date: Wed, 23 Dec 2026 23:44:40 GMT
location: /organizador/eventos/evt_jta6rh?recado=Evento+cancelado
HTTP_CODE=303
--- listagem da API filtrada por E3 (esperado []) ---
[]
--- vitrine contem "E3 - Workshop"? (esperado 0) ---
0
--- compra de E3 pela API (esperado 404 event_not_available) ---
{"error":"event_not_available"}
404
```

### F7-C2 — Em até 10 s, confirmados → refunded e pendentes → cancelled

- **Veredito:** aprovado
- **Comando/efeito:** o relógio começou **imediatamente antes** do `POST` do cancelamento de E3.
  Antes de cancelar: **T6** (`…0001`) = `confirmed`; **T5** (`…0003`, lento) = `pending`; **T5b**
  (`…0004`, lento) = `pending`; **T7** (`…0002`) = `declined`. Depois do `POST`, mediu-se o tempo
  até T6 virar `refunded` e T5 virar `cancelled`.
- **Evidência:**
```
--- status ANTES do cancelamento ---
T5  (tkt_3ujnns) = pending     # lento 0003
T5b (tkt_5hpe9t) = pending     # lento 0004
T6  (tkt_zhfx2r) = confirmed   # rapido 0001
T7  (tkt_ydvnsh) = declined    # rapido 0002

--- F7-C2: T6 (esperado refunded) ---
T6 = refunded
--- F7-C2: T5 (esperado cancelled) ---
T5 = cancelled
gastou 173 ms  (tem de ser <= 10000)

--- contagem por status no banco (E3) ---
  status   | count
-----------+-------
 cancelled |     2     (T5 e T5b, eram pending)
 declined  |     1     (T7, intocado)
 refunded  |     1     (T6, era confirmed)
(3 rows)
```
  Gastou **173 ms**, muito abaixo do teto de 10 000 ms; a transição é síncrona no request.

### F7-C3 — Irreversível: não edita nem republica

- **Veredito:** aprovado
- **Comando/efeito:** `POST .../editar` com o formulário **completo** (nome, inicio, local, lotacao,
  preco); `POST .../publicar`; `status` de E3 no banco; inspeção da página de gestão de E3.
- **Evidência:**
```
--- editar E3 com formulario COMPLETO ---
HTTP_CODE=400
--- publicar E3 ---
HTTP_CODE=400
--- status E3 no banco (esperado cancelled) ---
  status
-----------
 cancelled
(1 row)

--- pagina de gestao de E3: 'Cancelar evento' presente? (esperado 0) ---
0
--- pagina de gestao de E3: form /editar presente? (esperado 0) ---
0
```
  Editar e republicar recusados; o evento permanece `cancelled`; nem o botão de cancelar nem o
  formulário de editar aparecem na página.

### F7-C4 — Só o organizador dono cancela

- **Veredito:** aprovado
- **Comando/efeito:** organizador **B** tenta cancelar **E4** (`evt_gtkc9u`), que é de A.
- **Evidência:**
```
--- B cancela E4 (de A) ---
(... página "Não encontrado" / "Evento não encontrado." ...)
HTTP_CODE=404
--- status E4 no banco (esperado published) ---
  status
-----------
 published
(1 row)
```
  A recusa vem como `404` (página de erro do produto, sem vazar dado de A) e o evento de A
  permanece `published`.

### X11 — Só evento `published` pode ser cancelado

- **Veredito:** aprovado
- **Comando/efeito:** **E_DRAFT** (`evt_zbsjrv`, rascunho de A, nunca publicado). A tenta cancelá-lo.
- **Evidência:**
```
--- A cancela E_DRAFT ---
HTTP_CODE=400
--- status E_DRAFT no banco (esperado draft) ---
 status
--------
 draft
(1 row)
```
  Cancelar rascunho é recusado e o evento continua `draft`.

### X12 — Os ingressos transicionados são exatamente os que F4 criou

- **Veredito:** aprovado
- **Comando/efeito:** contagem por status dos ingressos de E3 (cancelado) e conferência do ingresso
  `declined` (T7, cartão `…0002`, recusa rápida) comprado **antes** de cancelar.
- **Evidência:**
```
--- T7 (declined rapido) intocado? (esperado declined) ---
T7 = declined
--- contagem por status em E3 ---
  status   | count
-----------+-------
 cancelled |     2     (T5 e T5b, eram pending)
 declined  |     1     (T7, permanece declined)
 refunded  |     1     (T6, era confirmed)
(3 rows)
```
  Os `confirmed` viraram `refunded`; os `pending` (T5 e T5b) viraram `cancelled`; o `declined`
  permaneceu `declined`.

### X13 — As duas respostas tardias (`…0003` e `…0004`) não ressuscitam o ingresso

- **Veredito:** aprovado
- **Comando/efeito:** **T5** (`…0003`, lento, o gateway **aprova**) e **T5b** (`…0004`, lento, o
  gateway **recusa**) foram comprados **antes** do cancelamento de E3 (`cancelado_em` =
  `23:44:41`); o gateway só respondeu **depois**. Esperou-se até os **45 s** da compra de T5,
  conferiram-se os status e as cobranças no gateway (`$GW/cobrancas`).
- **Evidência:**
```
t desde a compra de T5: 45 s
--- T5 pela API (esperado cancelled) ---
cancelled
--- T5b pela API (esperado cancelled) ---
cancelled
ref5=cob_yatvkc2k  ref5b=cob_863jqkna

--- T5 e T5b no banco: status, resposta_do_gateway_em, referencia ---
     id     |  status   |    resposta_do_gateway_em     | referencia_pagamento
------------+-----------+-------------------------------+----------------------
 tkt_3ujnns | cancelled | 2026-12-23 23:45:08.665578+00 | cob_yatvkc2k
 tkt_5hpe9t | cancelled | 2026-12-23 23:45:10.440344+00 | cob_863jqkna

--- E3 cancelado_em ---
     id     |  status   |         cancelado_em
------------+-----------+------------------------------
 evt_jta6rh | cancelled | 2026-12-23 23:44:41.06269+00

--- cobrancas no gateway p/ ref5 (0003) ---
{"referencia":"cob_yatvkc2k","final_cartao":"0003","resultado":"approved","atraso_ms":36250,"entregue":true,"entregue_em":"2026-12-23T23:45:08.693574+00:00"}
--- cobrancas no gateway p/ ref5b (0004) ---
{"referencia":"cob_863jqkna","final_cartao":"0004","resultado":"declined","atraso_ms":37741,"entregue":true,"entregue_em":"2026-12-23T23:45:10.514334+00:00"}
```
  As duas respostas chegaram **depois** do cancelamento (E3 cancelado às **23:44:41**; o gateway
  entregou às **23:45:08** e **23:45:10**, com `atraso_ms` de 36 250 ms e 37 741 ms) e as duas
  cobranças têm **`entregue: true`** com `entregue_em` preenchido — ou seja, a resposta **chegou ao
  produto** e mesmo assim os dois ingressos continuam `cancelled`. O `resposta_do_gateway_em`
  gravado no banco (23:45:08 / 23:45:10) confirma que o callback foi processado; o status não mudou
  porque `aplicar_resultado` (F3) só transiciona o que está `pending`.

### X14 — Organizador B recebe recusa; o evento de A continua publicado

- **Veredito:** aprovado
- **Comando/efeito:** organizador **B** tenta cancelar **E1** (`evt_m6yphe`), que é de A; confere-se
  a presença de E1 na listagem da API.
- **Evidência:**
```
--- B cancela E1 (de A) ---
HTTP_CODE=404
--- status E1 no banco (esperado published) ---
  status
-----------
 published
(1 row)
--- E1 presente na listagem da API? (esperado 1) ---
1
```

### X17 (parte de F7) — Estornados e Vagas disponíveis no painel do evento cancelado

- **Veredito:** aprovado
- **Comando/efeito:** painel de E3 após o cancelamento. Antes de cancelar, E3 tinha **1**
  `confirmed` (T6); logo Estornados esperado = 1 e Vagas = 0.
- **Evidência:**
```
--- bloco do painel de E3 ---
data-painel="confirmados">0
data-painel="pendentes">0
data-painel="check-ins">0
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 0,00
data-painel="estornados">1
```
  (O bloco de painel de F8 está presente neste worktree — o item **não** foi pulado.)

## Testes automatizados

- **Suíte da feature** (comando do contrato, trocando só as portas):
  ```
  cd .worktrees/avaliacao-f7 && WEB_PORT=8117 GATEWAY_PORTA=8217 DB_PORT=5517 \
    COMPOSE_PROJECT_NAME=catraca-av7 GATEWAY_SPEED=normal \
    docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_f7_cancelamento.py
  .........                                                                [100%]
  9 passed in 44.34s
  ```
  9 testes — inclui o X13 `lento` (espera a resposta real do gateway no modo `normal`) e o X17
  `integra` (rodou em vez de pular, porque F8 está presente no worktree).

## Contexto de gates (do coordenador, não desta avaliação)

Conforme orientado, **não** rodei `./scripts/gates.sh`. Registro, como contexto e não como prova
minha, que os gates do projeto (lint + suíte completa) foram rodados pelo **coordenador neste mesmo
commit** `618c5461f9d7d528126ebc241c06d8a6d50d5bad`: lint limpo e **151 testes** passando.

## Itens não executados

Nenhum. Todos os 9 itens do contrato (F7-C1, F7-C2, F7-C3, F7-C4, X11, X12, X13, X14, X17) foram
executados contra o produto real, na ordem, com a saída crua acima.

## Observações (fora do contrato)

1. **O contrato desta rodada já está consistente** — diferente da rodada anterior, o item X13 agora
   separa corretamente **T5** = cartão `…0003` (aprova) e **T5b** = cartão `…0004` (recusa), ambos
   `pending` no cancelamento e ambos `cancelled` depois; e o comando de edição do F7-C3 manda o
   formulário **completo**. Não encontrei defeito de contrato nesta execução.
2. **A recusa a organizador dono diferente é `404`** (página "Não encontrado" do produto), não um
   `403`; é o comportamento esperado pelo contrato ("recusa") e não vaza dado de A. Vale como
   registro de leitura, não como defeito. O `400` é usado para `draft` e para edição/republicação
   de evento cancelado.

## Encerramento

Todos os itens do contrato foram executados como um estranho, na ordem, e todos passaram. Ao final,
o ambiente do worktree (`catraca-av7`) foi derrubado com
`cd .worktrees/avaliacao-f7 && COMPOSE_PROJECT_NAME=catraca-av7 docker compose down -v`.
Nenhum arquivo de produto foi alterado e nada foi commitado.
