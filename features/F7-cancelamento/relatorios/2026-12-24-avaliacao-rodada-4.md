# Relatório de avaliação — F7 (Cancelamento do evento) — rodada 4

- **Data:** 2026-12-24 (01:49 UTC)
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (`git rev-parse HEAD` no worktree
  `.worktrees/avaliacao-f7`, branch `avaliacao/f7-rodada-4`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F7-cancelamento/contrato.md`
- **Ambiente:** projeto compose `catraca-av-f7`, produto em `http://localhost:8117`, gateway
  simulado em `http://localhost:8217` (`GATEWAY_SPEED` padrão — rápidos 2–5 s, lentos 30–40 s),
  banco com porta host `5517`. Subida e derrubada com `./scripts/up.sh`/`./scripts/down.sh`
  usando o prefixo `WEB_PORT=8117 GATEWAY_PORTA=8217 DB_PORT=5517 COMPOSE_PROJECT_NAME=catraca-av-f7`.
- **Escopo:** os 9 itens do contrato foram executados na ordem. Não rodei `./scripts/gates.sh` (o
  contrato de F7 não o pede; a suíte do projeto é responsabilidade dos gates do coordenador).
- **Nota do visor (não é defeito):** o cabeçalho `X-Api-Key` aparece mascarado como `***` nas
  ferramentas de leitura desta máquina. Confirmei os bytes do arquivo (`base64` da linha):
  o contrato usa literalmente `X-Api-Key: $KEY`, e `$KEY=catraca-parceiro-local` (README). Usei
  `$KEY`; nada foi substituído. É ruído do visor, não do repositório.

## Resumo

Os **9 itens** do contrato foram executados na ordem e **todos aprovados** (F7-C1, F7-C2, F7-C3,
F7-C4, X11, X12, X13, X14, X17 — 0 reprovados). O ponto crítico — a corrida da resposta tardia do
gateway (R11/X13) — foi provado com **os dois cartões lentos**: T5 (`…0003`, o gateway **aprova**) e
T5b (`…0004`, o gateway **recusa**), comprados **antes** do cancelamento de E3 e respondidos
**depois** dele (entregues às 01:48:58/59, contra cancelamento às 01:48:32); nos dois casos os
ingressos permaneceram `cancelled`. As três mudanças desta rodada no contrato funcionaram como
escrito: o pré-requisito define `status_ticket` e `espera_status` (F7-C2 usou `espera_status` sem
erro), o bloco de tempo do F7-C2 é executável em **segundos** (`gastou 0 s`, teto 10) e a linha de
data do formulário tem alternativa portátil (`date -d` respondeu `2027-01-24T20:00`).

## IDs criados no estado de partida

```
E1=evt_6sucnx  E4=evt_m22dxh  E_DRAFT=evt_btqwep  E3=evt_8v48ga
T5=tkt_tuc57q  T5b=tkt_b9k5fe  T6=tkt_59kxb2  T7=tkt_sjw2h2
status pós-setup: T6=confirmed  T7=declined  T5=pending  T5b=pending
```

## Item a item

### F7-C1 — Cancelar tira da vitrine e da API; compra posterior dá `404 event_not_available`

- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos/$E3/cancelar`; listagem da API filtrada por E3;
  `grep -c` do nome na vitrine; `POST /api/partner/events/$E3/purchases`.
- **Evidência:**
```
--- POST cancelar E3 (resposta + http) ---

303
--- API listando E3 (esperado []) ---
[]
--- vitrine: grep -c NOME_E3 (esperado 0) ---
0
--- compra pos-cancelamento (esperado 404 event_not_available) ---
{"error":"event_not_available"}
404
```
E3 saiu da listagem da API e da vitrine, e a compra posterior respondeu `404 event_not_available`.

### F7-C2 — Em até 10 s, confirmados → refunded e pendentes → cancelled

- **Veredito:** aprovado
- **Comando/efeito:** relógio (`date +%s`) iniciado **imediatamente antes** do `POST` de
  cancelamento do F7-C1; `espera_status "$T6" refunded 10` e `espera_status "$T5" cancelled 10`.
- **Evidência:**
```
INICIO=1798076912 (01:48:32 UTC)
espera T6=refunded: refunded
espera T5=cancelled: cancelled
gastou 0 s (teto 10)
--- status crus ---
T6=refunded T5=cancelled
--- contagem por status (evento E3) ---
  status   | count
-----------+-------
 cancelled |     2
 declined  |     1
 refunded  |     1
(3 rows)
```
T6 (`confirmed`) virou `refunded` e T5 (`pending`) virou `cancelled` em **0 s** (≤ 10 s). No banco,
E3 tem 2 `cancelled` (T5, T5b), 1 `refunded` (T6) e 1 `declined` (T7).

### F7-C3 — Irreversível: não edita nem republica

- **Veredito:** aprovado
- **Comando/efeito:** `POST .../editar` com o formulário **completo** (nome, inicio, local, lotacao,
  preco); `POST .../publicar`; `select status` de E3; inspeção dos botões na página de gestão.
- **Evidência:**
```
--- POST editar (form completo) ---

400
--- POST publicar ---

400
--- status no banco (esperado cancelled) ---
 cancelled
--- botao editar/republicar na pagina de gestao de E3 ---
ocorrencias de 'editar' na pagina: 0
ocorrencias de 'republicar'/'publicar' na pagina: 0
```
Edição e publicação recusadas (`400`), evento permanece `cancelled`, e a página de gestão não traz
os botões de editar/republicar.

### F7-C4 — Só o organizador dono cancela

- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos/$E4/cancelar` com o cookie de **B** (E4 é de A);
  `select status` de E4.
- **Evidência:**
```
--- POST cancelar E4 com cookie de B ---
  <title>Não encontrado · Catraca</title>
  <h1>Não encontrado</h1>
  <p>Evento não encontrado.</p>
404
--- status de E4 (esperado published) ---
 published
```
B recebeu recusa (`404` "Evento não encontrado" — do ponto de vista de B o evento nem existe, sem
vazar dado de A) e o evento de A permaneceu `published`.

### X11 — Só evento `published` pode ser cancelado

- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos/$E_DRAFT/cancelar` (rascunho de A); `select status`
  de E_DRAFT; presença de E_DRAFT na API.
- **Evidência:**
```
--- POST cancelar E_DRAFT ---
  <h1>Não foi possível concluir</h1>
  <p class="falha">Só um evento publicado pode ser cancelado.</p>
400
--- status de E_DRAFT (esperado draft) ---
 draft
--- E_DRAFT na API (esperado ausente) ---
[]
```
Cancelar rascunho foi recusado (`400`), o evento continua `draft` e não aparece na API.

### X12 — Os ingressos transicionados são exatamente os que F4 criou

- **Veredito:** aprovado
- **Comando/efeito:** contagem por status dos ingressos de E3; linha do `declined` (T7); contagem
  global para provar que nenhum outro evento foi tocado.
- **Evidência:**
```
--- contagem por status de E3 (order by status) ---
  status   | count
-----------+-------
 cancelled |     2
 declined  |     1
 refunded  |     1
--- linha do declined (T7) intocado ---
     id     |  status
------------+----------
 tkt_sjw2h2 | declined
--- contagem global por status ---
  status   | count
-----------+-------
 cancelled |     2
 declined  |     1
 refunded  |     1
```
Os `confirmed` de E3 viraram `refunded`; os `pending` viraram `cancelled`; o `declined` (T7)
permaneceu `declined`. A contagem global é igual à de E3 (E3 é o único evento com ingressos), logo
nenhum ingresso de outro evento foi afetado.

### X13 — As duas respostas tardias (`…0003` e `…0004`) não ressuscitam o ingresso

- **Veredito:** aprovado
- **Comando/efeito:** `sleep 45` (bloco literal do contrato); status de T5 e T5b; consulta às
  cobranças de T5/T5b no gateway.
- **Evidência:**
```
t0=1798076941  t1=1798076986  (sleep 45 literal)
T5  status (esperado cancelled): cancelled
T5b status (esperado cancelled): cancelled
ref5=cob_gemcs8ub ref5b=cob_ey25vynd
--- cobranca T5 (…0003) no gateway ---
{"final_cartao":"0003","resultado":"approved","entregue":true,"entregue_em":"2026-12-24T01:48:59.167930+00:00"}
--- cobranca T5b (…0004) no gateway ---
{"final_cartao":"0004","resultado":"declined","entregue":true,"entregue_em":"2026-12-24T01:48:58.273556+00:00"}
```
O gateway gravou **`approved`** na cobrança de T5 (`…0003`) e **`declined`** na de T5b (`…0004`),
ambas com **`entregue:true`** e `entregue_em` às 01:48:58/59 — **~26 s depois** do cancelamento
(01:48:32). Ou seja: a resposta chegou ao produto e o produto a **ignorou**; os dois ingressos
continuaram `cancelled`. Blindagem de `aplicar_resultado` (F3/E13) confirmada.

### X14 — Organizador B recebe recusa; o evento de A continua publicado

- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos/$E1/cancelar` com cookie de B; contagem de E1 na
  API.
- **Evidência:**
```
--- POST cancelar E1 com cookie de B ---
  <title>Não encontrado · Catraca</title>
  <h1>Não encontrado</h1>
404
E1 presente na API (esperado 1): 1
status de E1 no banco: published
```
B recebeu recusa (`404`) e E1 (de A) continua publicado e presente na API.

### X17 (parte de F7) — Estornados e Vagas disponíveis no painel do evento cancelado

- **Veredito:** aprovado
- **Comando/efeito:** abrir a página de gestão de E3 (com F8 na `main`) e ler o bloco do painel.
  Antes do cancelamento, E3 tinha **1** ingresso `confirmed` (T6).
- **Evidência:**
```
--- bloco do painel de E3 (data-painel) ---
"confirmados">0
"pendentes">0
"check-ins">0
"vagas-disponiveis">0
"estornados">1
```
Estornados = **1** (= o único confirmado que E3 tinha antes de cancelar) e Vagas disponíveis =
**0**, exatamente o esperado. Verificação plena pertence ao contrato de F8.

## Mapa critério → veredito

| Critério (PRD) | Item do contrato | Veredito |
|---|---|---|
| F7-C1 | Sai da vitrine/API e compra dá 404 | aprovado |
| F7-C2 | Confirmados→refunded, pendentes→cancelled em ≤10 s | aprovado |
| F7-C3 | Irreversível | aprovado |
| F7-C4 | Só o dono cancela | aprovado |
| X11 (E11) | Só `published` cancela | aprovado |
| X12 (E12) | Transição exata dos ingressos | aprovado |
| X13 (E13) | As duas respostas tardias não ressuscitam | aprovado |
| X14 (E14) | B recusado, evento de A publicado | aprovado |
| X17 (E17) | Estornados e Vagas 0 (pleno em F8) | aprovado |

## Observações

- **Itens de tempo:** o único item sensível a tempo (F7-C2) fechou em `0 s`; não houve reprovação
  por tempo, logo não foi preciso repetir nenhum item isolado.
- **Sem defeitos.** O contrato desta rodada está internamente consistente: o pré-requisito define
  `status_ticket`/`espera_status`, o bloco de tempo é executável em segundos e a data do formulário
  tem alternativa portátil — as três coisas funcionaram como escrito. Nenhum achado para registrar
  em `docs/evidencias/`.
- **Ambiente derrubado** ao fim da avaliação (containers do projeto `catraca-av-f7` removidos).
