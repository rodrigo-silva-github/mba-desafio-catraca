# Relatório de avaliação — F6 (Check-in)

- **Data:** 2026-12-23
- **Commit avaliado:** bc070c9e3aca6cb515280645454c21471c27b194
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F6-checkin/contrato.md
- **Ambiente:** worktree `.worktrees/avaliacao-f6`, projeto compose `catraca-aval-f6`, produto em http://localhost:8366

## Resumo

Os 7 itens do contrato (F6-C1..C4, X08, X09, X10) foram executados. **Quanto ao produto, os 7 estão aprovados**: a lista ordenada de R10 produz as cinco mensagens exatas na ordem, o check-in grava `check_in_em` sem tocar no `status`, o `pending` não é marcado, o evento cancelado esconde o campo e responde `Evento cancelado`, o código não cruza eventos e B não faz check-in no evento de A (404). Nenhum defeito de produto apareceu. **O que falha é o contrato:** os comandos de check-in de F6-C1, escritos com `curl -sL -X POST`, reenviam POST ao alvo do redirect 303 (uma rota GET) e recebem **405 Method Not Allowed** — a mensagem nunca aparece na saída; os comandos `psql` de F6-C2/F6-C4 usam `codigo='C1'`/`'C2'` literais (nomes de variável) e devolvem 0 linhas. A suíte automatizada passa inteira: **17/17** da feature e **148/148** no total.

Observação de montagem do ambiente: a **seed só cria usuários** (ana/bruno/paula) — não cria E1/E2/E3 nem os ingressos. O "estado de partida" descrito no contrato teve de ser construído por mim (E1 publicado com C1 `confirmed` via vitrine e C2 `pending` via API; E2 de B com C3 `confirmed`; E3 de A com C6 `confirmed` e depois cancelado pela rota `POST /cancelar`, que **existe** nesta `main`). Os itens F6-C1..C4 compartilham o mesmo C1; quando um item consumia o C1, restaurei `check_in_em = null` antes do item seguinte para respeitar o "estado de partida" — cada item foi então exercitado a partir desse estado. Isso está detalhado no item e nos achados.

---

### F6-C1 — As cinco mensagens exatas, na ordem de R10
- **Veredito:** **aprovado** quanto ao produto; **o comando do contrato, como escrito, está reprovado** (ver ressalva)
- **Comando/efeito:** submeter, na página de gestão de E1 logado como A, um código inexistente, um `pending`, C1 e C1 de novo; abrir a página de E3 (cancelado).
- **Evidência — comandos EXATAMENTE como o contrato escreve:**
```
-- cmd1: curl -sL -b $JAR_A -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=ZZZZZZZZ' | grep -o 'Ingresso inválido para este evento'
{"detail":"Method Not Allowed"}
[HTTP final=405]
-- cmd2: ... -d 'codigo=C2' | grep -o 'Ingresso não confirmado'
{"detail":"Method Not Allowed"}
[HTTP final=405]
-- cmd3: ... -d 'codigo=C1' | grep -o 'Entrada liberada'
{"detail":"Method Not Allowed"}
[HTTP final=405]
-- cmd4: ... -d 'codigo=C1' | grep -o 'Ingresso já utilizado'
{"detail":"Method Not Allowed"}
[HTTP final=405]
-- cmd5: curl -s -b $JAR_A "$WEB/organizador/eventos/$E3" | grep -o 'Evento cancelado'
Evento cancelado
```
Os quatro comandos de check-in devolvem `405` e nenhuma das cinco mensagens. O quinto (a página, um GET) funciona.

- **Ressalva (defeito do contrato):** o comando usa `-X POST` **e** `-L`. Como o método foi fixado explicitamente com `-X`, o `curl` reusa POST na requisição seguinte ao redirect `303`, que cai numa rota **GET** (`/organizador/eventos/{id}`) → `405 Method Not Allowed`. A cadeia do POST em si está correta:
```
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_3g9v5t?checkin=Ingresso+inv%C3%A1lido+para+este+evento
```
- **Evidência — forma corrigida (`-sL -d`, sem `-X POST`; o `curl` troca para GET no 303), as cinco na ordem:**
```
1 inexistente -> Ingresso inválido para este evento
2 pending     -> Ingresso não confirmado
3 C1          -> Entrada liberada
4 C1 de novo  -> Ingresso já utilizado
5 E3 cancelado-> Evento cancelado
```
Exatamente as cinco mensagens de R10, na ordem. **O produto atende.**

- **Evidência extra — combinações que separam a ORDEM das linhas de R10** (montadas de propósito; se duas linhas trocassem de lugar, a mensagem mudaria):
```
-- (1<2) código INEXISTENTE em evento CANCELADO (E3):
Ingresso inválido para este evento        # e não "Evento cancelado"
-- (2<4) evento CANCELADO com ingresso JÁ UTILIZADO (C6, check_in_em forçado):
Evento cancelado                          # e não "Ingresso já utilizado"
-- (3<4) ingresso PENDENTE que JÁ TEM check-in (K3GX846U: status=pending, check_in_em preenchido):
Ingresso não confirmado                   # e não "Ingresso já utilizado"
```
A ordem da máquina de decisão está correta nas três fronteiras.

---

### F6-C2 — Check-in de um `confirmed` grava `checkedIn` e o painel conta Check-ins 1
- **Veredito:** **aprovado** (produto). Ressalva de comando no `psql` (ver abaixo).
- **Comando/efeito:** submeter C1 (`confirmed`); consultar o ingresso pela API e o painel.
- **Evidência:**
```
-- check-in de C1:
Entrada liberada
-- curl -s -H "X-Api-Key: *** " http://localhost:8366/api/partner/tickets/$T1 | jq '.checkedIn'
true
-- docker compose exec -T db psql -U catraca -d catraca -c "select codigo, status, check_in_em from ingressos where codigo='ZAHP73TZ';"
  codigo  |  status   |         check_in_em
----------+-----------+-----------------------------
 ZAHP73TZ | confirmed | 2026-12-23 22:21:22.1831+00
-- painel de E1:  data-painel="check-ins">1   (Confirmados permaneceu 1)
```
`checkedIn` vira `true`, `check_in_em` deixa de ser NULL, `status` continua `confirmed` e o painel mostra Check-ins 1. **Atende.**

- **Ressalva (defeito do contrato):** o comando do banco escrito no contrato é
  `... psql ... -c "select check_in_em from ingressos where codigo='C1';"`.
  `C1` é o **nome da variável** que guarda o código; escrito literalmente, o comando devolve **0 linhas**:
```
 check_in_em
-------------
(0 rows)
```
  Com o código real (`'ZAHP73TZ'`) a linha aparece, como acima. O mesmo vale para o `$API/api/partner/...`: no README `$API` é a base (`http://localhost:8000`), mas o contrato o usa como base **e** com o sufixo `/api/partner` — ambiguidade menor, resolvida usando a base do host.

---

### F6-C3 — O mesmo código não libera duas vezes
- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C1 duas vezes seguidas (a partir do estado de partida: C1 `confirmed`, sem check-in).
- **Evidência:**
```
-- 1o check-in -> Entrada liberada
-- 2o check-in -> Ingresso já utilizado
-- painel check-ins depois do 2o (deve continuar 1): 1
```
A primeira resposta libera; a segunda diz `Ingresso já utilizado`; o painel **continua** Check-ins 1 (o timestamp não é reescrito — confirmado também no teste automatizado `test_f6_c3_segundo_check_in_devolve_ja_utilizado_e_nao_reescreve`). **Atende.**

---

### F6-C4 — `pending` responde "Ingresso não confirmado" e não é marcado
- **Veredito:** **aprovado** (produto). Ressalva de comando no `psql`.
- **Comando/efeito:** submeter um ingresso `pending` (compra pela API com cartão `…0004`).
- **Evidência:**
```
-- pending fresco: tid=tkt_kuxsge code=NB9YAXRU status=pending
-- check-in do pending -> Ingresso não confirmado
-- docker compose exec -T db psql -U catraca -d catraca -c "select codigo, status, check_in_em from ingressos where codigo='NB9YAXRU';"
  codigo  | status  | check_in_em
----------+---------+-------------
 NB9YAXRU | pending | 
```
Mensagem `Ingresso não confirmado`; no banco `check_in_em` continua NULL e `status` continua `pending`. **Atende.**

- **Ressalva (defeito do contrato):** o comando do banco usa `codigo='C2'` literal — devolve **0 linhas**:
```
 status | check_in_em
--------+-------------
(0 rows)
```
- **Nota de timing:** o cartão `…0004` decide em 30–40 s (modo padrão). Para o item valer com o `status` ainda em `pending`, o check-in foi feito dentro dessa janela; o ingresso `C2` montado no início já havia virado `declined` quando tentei reaproveitá-lo, então usei um `pending` fresco. `declined` também cai no ramo 3 ("não confirmado"), mas o contrato pede literalmente `status pending`.

---

### X08 — Formulário de check-in na página de gestão; cancelado mostra "Evento cancelado"
- **Veredito:** **aprovado**
- **Comando/efeito:** abrir a página de gestão de um evento publicado (E1) e de um cancelado (E3).
- **Evidência:**
```
-- E1 (publicado) tem o campo name="codigo": name="codigo"
-- E3 (cancelado) mostra 'Evento cancelado': Evento cancelado
-- E3 (cancelado) tem o campo name="codigo"? (esperado 0): 0
```
O publicado tem o campo de check-in; o cancelado mostra `Evento cancelado` **no lugar do campo** (a forma que o próprio contrato assume). **Atende.**

---

### X09 — O código de "Meus ingressos" é o aceito; não cruza eventos
- **Veredito:** **aprovado**
- **Comando/efeito:** usar o código exibido em "Meus ingressos" (C1, comprado na vitrine) no check-in de E1; usar o código de outro evento (C3, do evento E2 de B) no check-in de E1.
- **Evidência:**
```
-- C1 (comprado na vitrine, lido de class="codigo"> em /meus-ingressos) no check-in de E1 -> Entrada liberada
-- C3 (código do evento E2) no check-in de E1 -> Ingresso inválido para este evento
-- C3 (do E2) ficou marcado? select codigo, evento_id, check_in_em where codigo='VCCZUZDE':
  codigo  | evento_id  | check_in_em
----------+------------+-------------
 VCCZUZDE | evt_j5ar8k |
```
O código de E1 é aceito; o de E2 cai no ramo 1 (inválido) e **não é marcado**. O lookup por `(evento_id, codigo)` está correto. **Atende.**

---

### X10 — O organizador B não faz check-in no evento de A
- **Veredito:** **aprovado**
- **Comando/efeito:**
```
curl -s -b /tmp/catraca-f6-cookB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1' -w '\n%{http_code}\n'
```
- **Evidência:**
```
-- C1 antes da tentativa de B:
  codigo  | check_in_em
----------+-------------
 ZAHP73TZ |
-- tentativa de B:
[HTTP=404]
   'Entrada liberada' no corpo? (esperado 0) -> 0
-- C1 depois da tentativa de B:
  codigo  | check_in_em
----------+-------------
 ZAHP73TZ |
```
Recusa com **404** (não revela o evento alheio), a mensagem de sucesso `Entrada liberada` **não** aparece e o `checkedIn` de C1 não muda. **Atende.**

---

## Itens não verificáveis por comando

O contrato lista dois pontos não verificáveis por comando; o que consegui verificar:

1. **Redação exata "na tela" / acentuação-HTML.** Verificado por `grep` sobre o HTML renderizado: as mensagens saem como texto simples (`<p class="mensagem" data-resultado-checkin>Ingresso não confirmado</p>`), sem entidade HTML, então o `grep` da mensagem acentuada funciona — **não** foi preciso inspeção visual. O acento também sobrevive ao redirect (chega como `%C3%A1` no `Location` e a página decodifica), travado pelo teste `test_f6_redirect_e_url_valida`.
2. **R10 admite "Evento cancelado no lugar do campo OU na lista".** A implementação escolheu a **primeira** forma (o campo sai de cena e fica `<p class="mensagem">Evento cancelado</p>`), que é o que este contrato assume — logo X08 e a última linha de F6-C1 são verificáveis como escritos (por `grep` no HTML).

---

## Achados fora do contrato

1. **O comando de check-in do contrato não roda como escrito (`-X POST` + `-L`).** É o achado mais relevante. Os itens F6-C1/C2/C3 dependem de `curl -sL -X POST ... -d ... | grep ...`; o `curl` (8.18.0 neste ambiente) reusa o método fixado por `-X` na requisição seguinte ao `303`, que é uma rota GET → `405 Method Not Allowed`, e o `grep` devolve vazio. Quem executar o contrato ao pé da letra conclui, erradamente, que a feature não responde. A forma correta é **remover o `-X POST`** (o `-d` já implica POST e o `curl` troca para GET no `303`) ou fazer o POST sem `-L` e buscar o `Location` num GET separado — que é exatamente o que `scripts/fluxo-do-avaliador.sh` faz na função `checkin()`. **Defeito de contrato, não de produto.**

2. **Os comandos `psql` usam os nomes das variáveis como literais.** `where codigo='C1'` e `where codigo='C2'` tratam `C1`/`C2` como o texto do código, mas no contrato são variáveis (`cujo código é C1`). Como escritos, devolvem 0 linhas. O contrato deveria usar `'$C1'`/`'$C2'` (ou deixar claro que C1/C2 são os códigos literais). Defeito de contrato.

3. **O "estado de partida" do contrato não existe na seed.** A seed cria apenas os três usuários. O contrato descreve E1/E2/E3 e os ingressos C1/C2/C6 como se já estivessem no ambiente; na prática eles só existem depois de percorrer o fluxo do avaliador (ou de montá-los à mão, como fiz). Um avaliador que siga só o contrato de F6, num ambiente recém-subido, não encontra E1. Recomendo o contrato declarar como montar o estado (ou apontar para os passos correspondentes do fluxo).

4. **E3 cancelado é producível nesta `main`.** O cabeçalho do `tests/test_f6_checkin.py` afirma que "hoje não há rota de cancelamento" (F7 seria onda 4). Isso está **desatualizado**: a rota `POST /organizador/eventos/{evento_id}/cancelar` (F7) está registrada (`app/catraca/features/cancelamento/rotas.py` + `features/__init__.py`) e respondeu `303` quando cancelei E3. Não foi preciso forçar `status='cancelled'` no banco.

5. **O docstring do `test_f6_checkin.py` acusa um teste alheio que, na verdade, passa.** Ele diz que o teste de F4 `test_x09_...` "afirma que o cabeçalho contém um espaço LITERAL ... por isso ele não passa — é um teste alheio incorreto". O `test_x09_codigo_de_meus_ingressos_e_o_que_o_checkin_aceita` de `test_f4_vagas_e_compra.py` **decodifica** o `?checkin=` (`_mensagem_do_check_in` via `parse_qs`) e asserta `"Entrada liberada"` — ele passa. A suíte inteira passa (148/148), o que desmente o comentário. Incoerência de documentação dentro do código de teste de F6 (não afeta o produto).

6. **`jq` no comando de F6-C2.** O contrato usa `| jq '.checkedIn'`; `jq` existe neste ambiente (`/usr/bin/jq`) e o comando funciona. Sem `jq`, seria preciso trocar por `grep`/`python -c`. Registro por completude.

7. **Compartilhamento de C1 entre os itens do contrato.** F6-C1 consome C1 (usa-o uma vez como "liberada" e outra como "já utilizado"); F6-C2 e F6-C3 voltam a submeter C1 esperando "liberada". Executados em sequência, sem restaurar o estado, F6-C2 responderia `Ingresso já utilizado`. Interpretei cada item como começando do "estado de partida" (C1 `confirmed` sem check-in) e restaurei `check_in_em = null` antes dos itens que consomem C1. Não é defeito do produto; é o contrato não deixar explícito se os itens são independentes ou uma sequência única.

---

## Testes automatizados (evidência adicional)

```
# COMPOSE_PROJECT_NAME=catraca-aval-f6 WEB_PORT=8366 GATEWAY_PORTA=8466 DB_PORT=5566 \
#   docker compose --profile testes run --rm testes pytest -q /testes/test_f6_checkin.py
.................                                                        [100%]
17 passed in 6.40s

# ... pytest -q /testes   (suíte inteira)
........................................................................ [ 48%]
........................................................................ [ 97%]
....                                                                     [100%]
148 passed in 148.11s (0:02:28)
```

A suíte da feature (17) e a suíte completa (148) passam, contra o ambiente de verdade (sem mock), no modo padrão do gateway.
