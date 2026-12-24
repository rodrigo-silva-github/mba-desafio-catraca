# Relatório de avaliação — F6 (Check-in) — rodada 4

- **Data:** 2026-12-24
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (conferido com `git rev-parse HEAD` dentro de `.worktrees/avaliacao-f6`, branch `avaliacao/f6-rodada-4`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F6-checkin/contrato.md`
- **Spec de referência:** `features/F6-checkin/spec.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f6`, projeto compose `catraca-av-f6`, produto em `http://localhost:8116`, gateway em `http://localhost:8216`, banco em `5516`. Subida com `WEB_PORT=8116 GATEWAY_PORTA=8216 DB_PORT=5516 COMPOSE_PROJECT_NAME=catraca-av-f6 ./scripts/up.sh`. O contrato usa `localhost:8000`; troquei só as portas e mantive o caminho `COMPOSE_PROJECT_NAME` em cada `docker compose exec` (sem ele o compose usa o nome do diretório, `avaliacao-f6`, e cai em outro banco).

## Resumo

Os **7 itens** do contrato (F6-C1..C4, X08, X09, X10) foram executados por mim, na ordem, contra o ambiente de verdade. **7 aprovados, 0 reprovados.** Nenhum defeito de produto apareceu. Nenhum item de TEMPO entrou em jogo no F6, então não houve repetição por carga.

Estado de partida montado pelo **caminho manual** do próprio contrato (a seed cria só os usuários): **E1**=`evt_j74paq` (publicado) com **C1**=`46KQH84V` (`confirmed`, vitrine, cartão …0001), **C2**=`6GEZ6HWP` (API, cartão …0004) e `ticketId` **T1**=`tkt_tu39x6`; **E3**=`evt_pjnu5c` (cancelado) com **C6**=`Y2SH2VMU` (`refunded`); **E2**=`evt_3bp8mk` (outro evento) com **C3**=`KCPMPTUF` para o X09. Os itens que consomem C1 começaram do estado de partida (`check_in_em = null` restaurado antes de cada um).

Os IDs e os comandos foram seguidos sem improviso. As duas observações de rodadas anteriores permanecem válidas: os comandos de check-in usam `-d` **sem** `-X POST` (e a mensagem aparece), e os `psql` interpolam `'$C1'`/`'$C2'`.

**Testes automatizados (rodados por mim, neste commit):** `test_f6_checkin.py` → **17 passed**; `test_concorrencia_edicao_e_cancelamento.py` → **2 passed** (a corrida do F6-C3, em verde). Contra o ambiente de verdade, sem mock.

---

### F6-C1 — As cinco mensagens exatas, na ordem de R10

- **Veredito:** **aprovado**
- **Comando/efeito:** submissões no formulário de check-in de E1 (logado como A): código inexistente; um `pending` (C2); C1; C1 de novo. Depois, abrir a página de E3 (cancelado).
- **Evidência (saída crua):**
```
== F6-C1.1 inexistente ==
Ingresso inválido para este evento
== F6-C1.2 pending C2 ==
Ingresso não confirmado
== F6-C1.3 C1 ==
Entrada liberada
== F6-C1.4 C1 repetido ==
Ingresso já utilizado
== F6-C1.5 E3 cancelado ==
Evento cancelado
Evento cancelado
Evento cancelado
Evento cancelado
== C2 status no momento ==
  codigo  | status  | check_in_em
----------+---------+-------------
 6GEZ6HWP | pending |
(1 row)
```
As **cinco** mensagens de R10 saíram **exatamente na ordem pedida**. Em E3 o texto `Evento cancelado` aparece 4× no HTML (cabeçalho do painel, aviso, data do cancelamento, aviso de bloqueio) — presente no lugar do campo. No momento deste item o C2 ainda estava `pending` (dentro da janela). Atende.

---

### F6-C2 — Check-in de um `confirmed` grava `checkedIn` e o painel conta Check-ins 1

- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C1 (`confirmed`, após reset); consultar o ingresso pela API e o painel.
- **Evidência (saída crua):**
```
== reset check-in de C1 ==
UPDATE 1
== F6-C2.1 submete C1 ==
Entrada liberada
== F6-C2.2 API checkedIn ==
true
== F6-C2.3 banco ==
  codigo  |  status   |          check_in_em
----------+-----------+-------------------------------
 46KQH84V | confirmed | 2026-12-24 01:38:55.013265+00
(1 row)
== F6-C2.4 painel de E1 ==
check-ins">1
confirmados">1
```
`checkedIn` = `true`; `check_in_em` deixou de ser NULL; `status` continua `confirmed`; o painel mostra **Check-ins 1** e **Confirmados 1** (inalterado). Atende.

---

### F6-C3 — O mesmo código não libera duas vezes

- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C1 duas vezes seguidas (partindo de C1 `confirmed` sem check-in); mais a corrida contra o cancelamento.
- **Evidência — as duas mensagens, o painel e o banco (saída crua):**
```
== reset check-in de C1 ==
UPDATE 1
== F6-C3.1 primeira ==
Entrada liberada
== F6-C3.2 segunda ==
Ingresso já utilizado
== F6-C3.3 painel apos segunda ==
check-ins">1
== F6-C3.4 banco (timestamp nao reescrito) ==
  codigo  |  status   |          check_in_em
----------+-----------+-------------------------------
 46KQH84V | confirmed | 2026-12-24 01:39:00.454447+00
(1 row)
```
A primeira libera, a segunda diz `Ingresso já utilizado` e o painel **continua** Check-ins 1 (o timestamp não é reescrito). Atende.
- **Evidência — a corrida (o encontro com F7), teste do repositório em verde:**
```
cd .worktrees/avaliacao-f6 && COMPOSE_PROJECT_NAME=catraca-av-f6 \
  docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 7.26s
```
O teste `test_r11_check_in_concorrente_nao_usa_ingresso_estornado` cancela o evento entre a leitura do ingresso e a gravação do check-in e exige que o produto **não** marque como usado o ingresso que virou `refunded` e que a resposta seja `Evento cancelado` (não `Entrada liberada`) — passou. Atende.

---

### F6-C4 — `pending` responde "Ingresso não confirmado" e não é marcado

- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C2 (comprado pela API com o cartão …0004); conferir o banco.
- **Evidência (saída crua):**
```
== C2 antes do check-in ==
  codigo  |  status  | check_in_em
----------+----------+-------------
 6GEZ6HWP | declined |
(1 row)
== F6-C4 mensagem ==
Ingresso não confirmado
== F6-C4 banco ==
  codigo  |  status  | check_in_em
----------+----------+-------------
 6GEZ6HWP | declined |
(1 row)
```
Mensagem `Ingresso não confirmado`; `check_in_em` continua NULL e o `status` **não** vira `confirmed`. Neste item o C2 já estava `declined` (passou a janela de 30–40 s); o contrato diz explicitamente que `declined` cai no mesmo ramo e também não marca — foi o observado. O caso estrito de `pending` foi exercitado no F6-C1.2 (mesmo C2 ainda `pending`, mesma mensagem). Atende.

---

### X08 — Formulário de check-in na página de gestão; cancelado mostra "Evento cancelado"

- **Veredito:** **aprovado**
- **Comando/efeito:** abrir a página de gestão (URL própria de R04) de um evento publicado (E1) e de um cancelado (E3).
- **Evidência (trechos de HTML):**
```
== E1 publicado ==
<section class="bloco check-in">
  <h2>Check-in</h2>
    <form method="post" action="/organizador/eventos/evt_j74paq/check-in" class="formulario-linha">
      <label for="codigo">Código do ingresso</label>
      <input id="codigo" name="codigo" maxlength="8" autocomplete="off" required>
      <button type="submit">Fazer check-in</button>
    </form>

== E3 cancelado ==
    <p class="mensagem">Evento cancelado</p>
```
Contagens: em E1 o `name="codigo"` aparece **1×** e a `action=".../check-in"` **1×**; em E3 o texto `Evento cancelado` aparece **4×** e o `name="codigo"` aparece **0×**. O evento publicado tem o campo de check-in; o cancelado mostra `Evento cancelado` no lugar do campo. Atende.

---

### X09 — O código de "Meus ingressos" é o aceito; não cruza eventos

- **Veredito:** **aprovado**
- **Comando/efeito:** usar o código exibido em "Meus ingressos" (compra de E1 na vitrine) no check-in de E1 (aceita); usar o código de um ingresso de **outro** evento (C3, de E2) no check-in de E1.
- **Evidência (saída crua):**
```
== reset check-in de C1 ==
UPDATE 1
== X09: codigos exibidos em Meus ingressos (participante) ==
class="codigo">46KQH84V
== X09: check-in de E1 com o codigo de E1 (C1) ==
Entrada liberada
== X09: check-in de E1 com o codigo de OUTRO evento (C3, de E2) ==
Ingresso inválido para este evento
== C3 pertence a E2? ==
  codigo  | evento_id
----------+------------
 46KQH84V | evt_j74paq
 KCPMPTUF | evt_3bp8mk
(2 rows)
```
O código `46KQH84V` — exatamente o exibido em "Meus ingressos" — foi aceito em E1 (`evt_j74paq`). O código `KCPMPTUF`, de E2 (`evt_3bp8mk`), cai no ramo 1 (`Ingresso inválido para este evento`) e não cruza. O lookup por `(evento_id, codigo)` está correto. Atende.

---

### X10 — O organizador B não faz check-in no evento de A

- **Veredito:** **aprovado**
- **Comando/efeito (como no contrato):**
```
curl -s -b /tmp/catraca-f6-cookB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d "codigo=$C1" -w '\n%{http_code}\n'
```
- **Evidência (saída crua, recortada):**
```
== reset check-in de C1 ==
UPDATE 1
== X10: B tenta check-in no evento de A (status + body) ==
  <h1>Não encontrado</h1>
  <p>Evento não encontrado.</p>
HTTP_STATUS=404
== X10: C1 foi marcado? (deve continuar NULL) ==
  codigo  |  status   | check_in_em
----------+-----------+-------------
 46KQH84V | confirmed |
(1 row)
```
B recebe **404** (`Evento não encontrado.`) — o evento de A nem é revelado a B; a mensagem `Entrada liberada` **não** aparece e o `checkedIn` de C1 **não** muda (segue NULL). Atende.

---

## Testes automatizados (evidência adicional, rodados por mim)

```
# test_concorrencia_edicao_e_cancelamento.py (a corrida do F6-C3)
..                                                                       [100%]
2 passed in 7.26s

# test_f6_checkin.py
.................                                                        [100%]
17 passed in 9.15s
```
Contra o ambiente de verdade (sem mock), via rede do compose.

## Itens não executáveis por comando

Nenhum. Todos os 7 itens foram executados com comando e produziram evidência crua.

## Notas sobre o contrato (não são defeito de produto)

1. **Os comandos de check-in funcionam como escritos** — `curl -sL -d ...` **sem** `-X POST`; as mensagens aparecem. Diferente de rodadas anteriores, neste commit o contrato já traz o aviso explícito sobre `-d`/`-X POST`/`-L`.
2. **Os `psql` usam `'$C1'`/`'$C2'`** (a variável interpolada), não nomes literais — as consultas devolveram as linhas esperadas.
3. **O "estado de partida" não vem da seed.** A seed cria só os usuários; segui o **caminho manual** do contrato para criar E1/E2/E3 e os ingressos. A seção **Estado de partida** declara isso explicitamente.
4. **E3 cancelado é producível nesta `main`:** a rota `POST /organizador/eventos/{id}/cancelar` (F7) respondeu `303` e cancelou E3 — não foi preciso forçar `status` no banco. O `refunded` de C6 saiu como efeito do cancelamento.
5. **Ruído do visor:** o cabeçalho `X-Api-Key` aparece mascarado como `***` em ferramentas de leitura desta máquina. Usei a variável `$KEY` (`catraca-parceiro-local`); não é defeito de contrato.
6. **Portas:** os `docker compose exec` exigem `COMPOSE_PROJECT_NAME=catraca-av-f6`; sem ele o compose assume o nome do diretório (`avaliacao-f6`) e consulta outro banco (retornou 0 linhas até eu passar a variável). Registro porque um estranho pode tropeçar nisso; não é defeito do produto.

## Contexto (NÃO é evidência minha)

Não rodei `./scripts/gates.sh` (oito avaliadores simultâneos nesta máquina). A suíte completa do projeto não foi executada por mim; para F6 rodei apenas os dois arquivos acima, cujos resultados estão acima. O estado final do ambiente foi derrubado com `WEB_PORT=8116 GATEWAY_PORTA=8216 DB_PORT=5516 COMPOSE_PROJECT_NAME=catraca-av-f6 ./scripts/down.sh`.
