# Relatório de avaliação — F7 (Cancelamento do evento)

- **Data:** 2026-12-23
- **Commit avaliado:** bc070c9e3aca6cb515280645454c21471c27b194
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F7-cancelamento/contrato.md
- **Ambiente:** worktree .worktrees/avaliacao-f7, projeto compose catraca-aval-f7, produto em http://localhost:8377 (gateway simulado em http://localhost:8477, em modo `normal` — atrasos do brief)

## Resumo

Os **9 itens** do contrato foram executados na ordem e **todos aprovados** (F7-C1, F7-C2, F7-C3, F7-C4,
X11, X12, X13, X14, X17). O ponto mais difícil — a corrida da resposta tardia do gateway (R11/X13) — foi
provado duas vezes, com os dois cartões lentos: uma compra `…0003` (aprovação) e uma `…0004` (recusa)
feitas **antes** do cancelamento e respondidas **depois** dele; nos dois casos o ingresso permaneceu
`cancelled`, sem ressurreição. A suíte da feature passou (9 testes) e a suíte inteira também (148 testes,
sem regressão). Não encontrei defeito de produto. Encontrei três arestas no próprio contrato, registradas
em "Achados fora do contrato".

## Item a item

### F7-C1 — Cancelar tira da vitrine e da API; compra posterior dá `404 event_not_available`

- **Veredito:** aprovado
- **Comando/efeito:** login do organizador A, criação e publicação de **E3** (`evt_gdcqzz`, lotação 5,
  R$ 50,00); `POST /organizador/eventos/$E3/cancelar`; listagem da API filtrada por E3; `grep` do nome na
  vitrine; `POST /api/partner/events/$E3/purchases`.
- **Evidência:**
```
--- POST cancelar E3 ---
HTTP/1.1 303 See Other
date: Wed, 23 Dec 2026 22:16:07 GMT
server: uvicorn
content-length: 0
location: /organizador/eventos/evt_gdcqzz?recado=Evento+cancelado

--- listagem da API filtrada por E3 (esperado []) ---
[]

--- vitrine contem o nome do evento? (esperado 0) ---
0

--- compra de E3 pela API (esperado 404 event_not_available) ---
{"error":"event_not_available"}
404
```

### F7-C2 — Em até 10 s, confirmados → refunded e pendentes → cancelled

- **Veredito:** aprovado
- **Comando/efeito:** antes de cancelar, **T6** = compra `…0001` (`tkt_r5cf5h`, confirmada) e **T5** =
  compra `…0003` (`tkt_epwax2`, ainda `pending` — o cartão lento não havia respondido). Cancelou-se E3 e
  conferiram-se os status e a contagem no banco. O próprio request de cancelamento levou **0,048 s** e a
  transição é síncrona.
- **Evidência:**
```
tempo do request de cancelamento: .047992314s

--- T6 (esperado refunded) ---
refunded

--- T5 (esperado cancelled) ---
cancelled

--- contagem por status no banco (E3) ---
  status   | count
-----------+-------
 cancelled |     1
 declined  |     1
 refunded  |     1
(3 rows)
```

### F7-C3 — Irreversível: não edita nem republica

- **Veredito:** aprovado
- **Comando/efeito:** `POST .../editar` (exatamente como no contrato, `-d 'nome=novo'`) e também com o
  formulário completo; `POST .../publicar`; `status` de E3 no banco; inspeção da página de gestão de E3.
- **Evidência:**
```
--- editar E3 EXATAMENTE como no contrato (-d 'nome=novo') ---
400
--- editar E3 com formulario COMPLETO ---
400
--- publicar E3 ---
400

--- status E3 no banco (esperado cancelled) ---
  status
-----------
 cancelled
(1 row)

--- pagina de gestao de E3: botao 'Cancelar evento' presente? (esperado 0) ---
0
--- marca de cancelamento (data-cancelamento=confirmado) presente? (esperado 1) ---
1
--- forms de acao na pagina de gestao de E3 ---
(sem saída — nenhum form de editar/cancelar/publicar/check-in)
```
  Para contraste, a mesma inspeção na página de um evento **publicado** (E4) mostra os três formulários:
```
action="/organizador/eventos/evt_znrbdq/cancelar"
action="/organizador/eventos/evt_znrbdq/check-in"
action="/organizador/eventos/evt_znrbdq/editar"
```
  (Ver a ressalva sobre o título "Editar evento" em "Achados fora do contrato".)

### F7-C4 — Só o organizador dono cancela

- **Veredito:** aprovado
- **Comando/efeito:** organizador **B** tenta cancelar **E4** (`evt_znrbdq`), que é de A.
- **Evidência:**
```
--- B tenta cancelar E4 (de A) ---
404

--- status de E4 no banco (esperado published) ---
  status
-----------
 published
(1 row)
```

### X11 — Só evento `published` pode ser cancelado

- **Veredito:** aprovado
- **Comando/efeito:** criou-se **EDRAFT** (`evt_7t7tdw`, rascunho, nunca publicado). A tenta cancelá-lo.
- **Evidência:**
```
--- A tenta cancelar EDRAFT ---
400

--- status de EDRAFT no banco (esperado draft) ---
 status
--------
 draft
(1 row)
```
  EDRAFT também nunca apareceu na vitrine nem na listagem da API (confirmado indiretamente: a listagem
  da API continha apenas `["evt_gdcqzz","evt_g5d924","evt_znrbdq"]` — E1, E3 e E4 publicados).

### X12 — Os ingressos transicionados são exatamente os que F4 criou

- **Veredito:** aprovado
- **Comando/efeito:** no evento cancelado E3, listar os ingressos por status. O cenário incluía um
  ingresso **`declined`** (`tkt_appn43`, cartão `…0002`, recusa rápida) comprado **antes** de cancelar,
  além de um `confirmed` (T6) e um `pending` (T5).
- **Evidência:**
```
--- T7 declined intocado? ---
declined

--- contagem por status no banco (E3) ---
  status   | count
-----------+-------
 cancelled |     1     (T5, era pending)
 declined  |     1     (T7, intocado)
 refunded  |     1     (T6, era confirmed)
(3 rows)
```
  O caso "nenhum ingresso de outro evento é afetado" (evento vizinho com um `confirmed` que não pode
  mudar) é coberto pelo teste automatizado `test_x12_transicao_exata_dos_ingressos`, que passou (ver
  seção de testes).

### X13 — Compra tardia continua `cancelled` 45 s depois

- **Veredito:** aprovado
- **Comando/efeito:** **T5** = compra de E3 com o cartão `…0003` (`tkt_epwax2`, atraso de ~30–40 s),
  feita **antes** do cancelamento; E3 foi cancelado com T5 ainda `pending` (virou `cancelled` no ato). A
  resposta tardia do gateway chegou depois. Conferiu-se o status de T5 depois do prazo e a cobrança no
  gateway (para provar que a resposta realmente chegou).
- **Evidência:**
```
--- T5 pela API (esperado cancelled) ---
{"ticketId":"tkt_epwax2","code":"5CQT8TTD","eventId":"evt_gdcqzz","status":"cancelled","checkedIn":false}

--- T5 no banco: status, resposta_do_gateway_em, referencia ---
  status   |    resposta_do_gateway_em     | referencia_pagamento
-----------+-------------------------------+----------------------
 cancelled | 2026-12-23 22:16:28.543294+00 | cob_xbc5ue76
(1 row)

--- cobrancas no gateway p/ a referencia de T5 (a resposta chegou) ---
{"referencia":"cob_xbc5ue76","final_cartao":"0003","valor_centavos":5000,"resultado":"approved","atraso_ms":31549,"entregue":true,"tentativas":1,"recebida_em":"2026-12-23T22:15:56.718044+00:00","entregue_em":"2026-12-23T22:16:28.571291+00:00"}

--- relogio vs cancelamento ---
agora=2026-12-23T22:16:33Z
         cancelado_em          | desde_cancelamento
-------------------------------+-------------------
 2026-12-23 22:16:08.252197+00 | 00:00:25.287524
```
  Ou seja: o evento foi cancelado às **22:16:08**, o gateway **aprovou** T5 às **22:16:28** (31,5 s após a
  compra, 20 s após o cancelamento) e mesmo assim o ingresso permaneceu `cancelled`. Recheck no marco de
  ~45 s da compra: `T5 apos espera: cancelled`.

  **Corrida adicional com o cartão `…0004` (recusa lenta), para cobrir o caso literal do PRD X13:**
  criou-se o evento **E6**, comprou-se `T8` (`tkt_58gm2x`, cartão `…0004`) e cancelou-se E6 **antes** da
  resposta; T8 virou `cancelled` no ato e assim permaneceu depois de o gateway recusar.
```
compra T8: {"ticketId":"tkt_58gm2x","code":"G878SRGQ","status":"pending"}
cancelar=303
T8 logo apos cancelar (esperado cancelled): cancelled

--- cobranca no gateway ---
{"referencia":"cob_rectd9sp","final_cartao":"0004","valor_centavos":5000,"resultado":"declined","atraso_ms":31118,"entregue":true,"tentativas":1,"recebida_em":"2026-12-23T22:16:51.569653+00:00","entregue_em":"2026-12-23T22:17:22.797857+00:00"}

--- T8 no banco (esperado cancelled) ---
  status   |    resposta_do_gateway_em
-----------+-------------------------------
 cancelled | 2026-12-23 22:17:22.774837+00
(1 row)

T8 pela API: cancelled
```

### X14 — Organizador B recebe recusa; o evento de A continua publicado

- **Veredito:** aprovado
- **Comando/efeito:** organizador B tenta cancelar **E1** (`evt_g5d924`), que é de A; confere-se a
  presença de E1 na listagem da API.
- **Evidência:**
```
--- B tenta cancelar E1 (de A) ---
404

--- E1 presente na listagem da API? (esperado 1) ---
1
```

### X17 (parte de F7) — Estornados e Vagas disponíveis no painel do evento cancelado

- **Veredito:** aprovado
- **Comando/efeito:** abriu-se o painel de E3 após o cancelamento. Antes de cancelar, E3 tinha **1**
  `confirmed` (T6), **1** `pending` (T5) e **1** `declined` (T7) — logo Estornados esperado = 1 e Vagas = 0.
- **Evidência:**
```
data-painel="confirmados">0
data-painel="pendentes">0
data-painel="check-ins">0
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 0,00
data-painel="estornados">1
```
  (O bloco de painel de F8 está presente neste worktree — o item **não** foi pulado.)

## Testes automatizados

- **Suíte da feature** (comando do contrato):
  ```
  COMPOSE_PROJECT_NAME=catraca-aval-f7 WEB_PORT=8377 GATEWAY_PORTA=8477 DB_PORT=5577 \
    docker compose --profile testes run --rm testes pytest -q /testes/test_f7_cancelamento.py
  .........                                                                [100%]
  9 passed in 42.88s
  ```
  (9 testes — inclui o X13 `lento`, que no modo `normal` espera a resposta real do gateway; e o X17, que
  rodou em vez de pular porque F8 está presente.)
- **Suíte inteira** (148 testes):
  ```
  COMPOSE_PROJECT_NAME=catraca-aval-f7 WEB_PORT=8377 GATEWAY_PORTA=8477 DB_PORT=5577 \
    docker compose --profile testes run --rm testes pytest -q /testes
  ........................................................................ [ 48%]
  ........................................................................ [ 97%]
  ....                                                                     [100%]
  148 passed in 138.58s (0:02:18)
  ```

## Itens não verificáveis por comando

- **"Em até 10 segundos" (F7-C2).** O contrato admite que o prazo não é verificável por um único
  comando. O que se observou: o `POST` de cancelamento levou **0,048 s** e a transição dos ingressos
  acontece **dentro do próprio request** (síncrona), então a janela de 10 s é satisfeita com folga
  mensurável. O estado conferido logo depois do request já era `refunded`/`cancelled`.
- **A blindagem de X13 depende de F3.** O contrato registra que, se `aplicar_resultado` não consultasse o
  estado do ingresso, o item reprovaria em F3 e não em F7. Verifiquei o mecanismo diretamente: depois do
  cancelamento, a resposta tardia do gateway gravou `resposta_do_gateway_em` mas **não** alterou o status
  (T5 e T8 continuaram `cancelled`), que é exatamente o comportamento de `pagamentos/webhook.py`
  (`aplicar_resultado` só transiciona o que está `pending`). Confirmado nos dois cartões lentos.

## Achados fora do contrato

Problemas, incoerências ou surpresas que o contrato não pede — inclusive no próprio contrato:

1. **X13 do contrato é internamente contraditório (defeito no contrato).** O "Estado de partida" define
   **T5** como a compra do cartão `…0003` (que **aprova**), e o F7-C2 espera T5 → `cancelled`. Mas o texto
   de X13 escreve "a compra T5 (cartão `…0004`? usar o `…0004` conforme o passo: a compra lenta que o
   gateway responderá 'recusado')" e espera T5 `cancelled` "quando o gateway responde **recusado**". Não dá
   para T5 ser `…0003` (aprova) e, ao mesmo tempo, "o gateway responder recusado" para T5. O PRD X13 fala
   do cartão `…0004`; o contrato misturou os dois. Tratei os dois casos separadamente (T5 = `…0003` na
   corrida principal; `T8` = `…0004` numa corrida dedicada) e ambos passaram — o defeito é do contrato, não
   do produto.

2. **Comando da vitrine em F7-C1 é um placeholder, não um comando.** `curl -s "$WEB/" | grep -c '<E3 na
   vitrine>'` não roda como está: `<E3 na vitrine>` não é o nome do evento. Substituí pelo nome real do
   evento ("Jazz no Porao E3"), que é a única leitura que faz sentido. O contrato devia dizer isso.

3. **Comando de editar em F7-C3 manda um formulário parcial.** `-d 'nome=novo'` envia só o campo `nome`;
   a rota responde `400`, mas não se pode atribuir a recusa ao cancelamento só por esse comando (poderia
   ser recusa por campos faltando). Rodei também com o **formulário completo** — também `400`, e o `status`
   no banco continuou `cancelled`, o que isola a causa. O contrato deveria mandar o formulário completo.

4. **O "Estado de partida" do contrato não define E1, E4 nem E_DRAFT.** Ele só descreve E3/T5/T6, mas os
   itens F7-C4 (usa E4), X11 (usa E_DRAFT) e X14 (usa E1) referenciam eventos que ninguém criou. Um
   avaliador estrito teria de inventá-los (foi o que fiz: E1 e E4 publicados por A; EDRAFT rascunho de A).
   O contrato deveria listá-los no estado de partida.

5. **Título estático "Editar evento" numa página de evento cancelado (cosmético).** Em `gestao.html`, o
   `<h2>Editar evento</h2>` é renderizado sempre; só o formulário/`Salvar` é substituído por um aviso
   ("Evento cancelado: não pode ser editado nem republicado") quando o status é `cancelled`. O contrato
   pede "o botão de editar não aparece" — isso é verdade (o form e o botão somem), mas o título permanece,
   o que pode confundir uma leitura por `grep`. Não é violação de R11; é ruído visual.

6. **`docker compose --profile testes run` recriou os containers `gateway` e `app` na primeira execução.**
   Não afetou resultado nenhum (o ambiente voltou `healthy`), mas é um efeito colateral a se conhecer:
   rodar a suíte pode recriar containers do ambiente no ar.

## Encerramento

Todos os itens do contrato foram executados como um estranho, na ordem, e todos passaram. O ambiente do
worktree (`catraca-aval-f7`) foi derrubado ao final com
`COMPOSE_PROJECT_NAME=catraca-aval-f7 WEB_PORT=8377 GATEWAY_PORTA=8477 DB_PORT=5577 docker compose down -v --remove-orphans`.
