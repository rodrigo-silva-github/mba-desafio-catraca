# Relatório de avaliação — F8 Painel do evento (rodada 4)

- **Data:** 2026-12-24 01:49 UTC
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (`git rev-parse HEAD` no worktree `.worktrees/avaliacao-f8`, branch `avaliacao/f8-rodada-4`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash

## Como este relatório foi produzido

Avaliação de contexto vazio: nenhuma conclusão foi herdada das rodadas anteriores. O contrato
`features/F8-painel/contrato.md` foi executado como um estranho — comandos na ordem, sem pular,
trocando apenas as portas do contrato pelas do worktree (o contrato usa `localhost:8000`; este
worktree sobe em `WEB_PORT=8118` / `GATEWAY_PORTA=8218` / `DB_PORT=5518`, projeto `catraca-av-f8`).
Nada foi corrigido, nenhum código de produto foi tocado. Toda a saída abaixo é a saída real dos
comandos.

Ambiente desta avaliação:

```
cd .worktrees/avaliacao-f8 && WEB_PORT=8118 GATEWAY_PORTA=8218 DB_PORT=5518 \
  COMPOSE_PROJECT_NAME=catraca-av-f8 ./scripts/up.sh
```

Containers no ar: `catraca-av-f8-app-1`, `catraca-av-f8-db-1`, `catraca-av-f8-gateway-1` (todos
*healthy*). Sondas: produto `GET /saude` = **200**, vitrine = **200**, gateway `GET /cobrancas` =
**200**.

### Estado de partida (caminho manual do contrato)

Rodei o "Caminho manual — exatamente o estado deste contrato" em um subprocesso isolado (nada
exportado para a sessão do shell). Saída do setup:

```
E1=evt_q2rxgp C1=4DC3YRP6 E3=evt_gmnfx8 E4=evt_9sm4fy E_FRESCO=evt_a3yzxx CF=AJMQZHC9
```

Cookies em `/tmp/catraca-f8-cookA.txt`, `/tmp/catraca-f8-cookB.txt`,
`/tmp/catraca-f8-participante.txt`; chave de parceiro `$KEY` (conta local da seed). Conferência do
estado inicial no banco, antes dos itens:

```
 evento_id  |  status   | count | receita_conf | com_checkin
------------+-----------+-------+--------------+-------------
 evt_9sm4fy | confirmed |     5 |         5000 |           0
 evt_a3yzxx | confirmed |     2 |        20000 |           0
 evt_gmnfx8 | refunded  |     1 |              |           0
 evt_q2rxgp | confirmed |     3 |        35000 |           1
(4 rows)
```

Bate com o contrato: E1 (`evt_q2rxgp`) com 3 confirmados (R$ 350,00) e 1 check-in; E3
(`evt_gmnfx8`) cancelado com 1 `refunded`; E4 (`evt_9sm4fy`) esgotado com 5 confirmados e 0
check-ins; E_FRESCO (`evt_a3yzxx`) com 2 confirmados e 0 check-ins.

### Teste automatizado da feature

```
$ WEB_PORT=8118 ... COMPOSE_PROJECT_NAME=catraca-av-f8 docker compose --profile testes run --rm \
    --no-deps testes pytest -q -p no:cacheprovider /testes/test_f8_painel.py
..............                                                           [100%]
14 passed in 14.37s
```

---

## F8-C1 — Confirmados inclui os check-ins; Check-ins conta só confirmados com check-in

**Veredito: APROVADO**

Ingresso novo: `$E_FRESCO` = `evt_a3yzxx` (2 confirmados, 0 check-ins), `CF` = `AJMQZHC9`.

Check-in do `CF` (espera a transição 0→1):

```
$ curl -s -b /tmp/catraca-f8-cookA.txt -X POST \
    "http://localhost:8118/organizador/eventos/evt_a3yzxx/check-in" -d "codigo=AJMQZHC9" -D -
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_a3yzxx?checkin=Entrada+liberada
```

Bloco do painel de `E_FRESCO` logo depois, e a contagem no banco:

```
data-painel="confirmados">2
data-painel="pendentes">0
data-painel="check-ins">1
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 200,00
data-painel="estornados">0

  status   | com_checkin | count
-----------+-------------+-------
 confirmed |           1 |     2
(1 row)
```

**Esperado:** após 1 check-in, Confirmados continua igual ao total `confirmed` (inclui o usado) e
Check-ins = 1 (no `$E_FRESCO`: Confirmados 2, Check-ins 0 → 1). **Obtido:** Confirmados **2**
(inalterado), Check-ins **0 → 1**, banco `confirmed 2 / com_checkin 1`. Confere.

---

## F8-C2 — Receita pelo preço de cada compra, não o preço atual

**Veredito: APROVADO**

Evento `E1` = `evt_q2rxgp` (três confirmados de R$ 100,00, R$ 100,00 e R$ 150,00; o preço foi
alterado entre as compras).

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_q2rxgp" | grep -o 'Receita[^0-9]*R\$ [0-9.,]*'
Receita</dt><dd class="numero" data-painel="receita">R$ 350,00

$ ... psql ... "select sum(preco_centavos) from ingressos where evento_id='evt_q2rxgp' and status='confirmed';"
  sum
-------
 35000
(1 row)

$ ... psql ... "select codigo, status, preco_centavos from ingressos where evento_id='evt_q2rxgp' order by preco_centavos;"
  codigo  |  status   | preco_centavos
----------+-----------+----------------
 DBZGBFXM | confirmed |          10000
 4DC3YRP6 | confirmed |          10000
 9GCUX8Y5 | confirmed |          15000
(3 rows)
```

**Esperado:** painel **Receita R$ 350,00**; a soma no banco é **35000** centavos (não o preço atual
do evento — R$ 150 — vezes 3 = R$ 450). **Obtido:** R$ 350,00 / 35000 (10000 + 10000 + 15000).
Confere. (O `grep` do contrato casou sem ajuste.)

---

## F8-C3 — Estornados conta `refunded` e não entra em Confirmados nem Receita

**Veredito: APROVADO**

Evento `E3` = `evt_gmnfx8` (cancelado).

```
 data-painel="confirmados">0
 data-painel="pendentes">0
 data-painel="check-ins">0
 data-painel="vagas-disponiveis">0
 data-painel="receita">R$ 0,00
 data-painel="estornados">1

  status  | count
----------+-------
 refunded |     1
(1 row)
```

**Esperado:** Estornados igual ao número de `refunded` (1); Confirmados 0 e Receita R$ 0,00. **Obtido:**
Estornados **1**, Confirmados **0**, Receita **R$ 0,00**; banco `refunded 1`. Confere.

---

## F8-C4 — Vagas disponíveis é o número de R05, zero em cancelado

**Veredito: APROVADO**

```
# E1 (evt_q2rxgp) — painel
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_q2rxgp" | grep -o 'Vagas disponíveis[^0-9]*[0-9]*'
Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0

# E1 — availableSeats da API de parceiros
$ curl -s -H "X-Api-Key: $KEY" ".../api/partner/events" | jq -c --arg e "evt_q2rxgp" 'map(select(.id==$e)) | .[0].availableSeats'
0

# E3 (evt_gmnfx8, cancelado) — painel
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_gmnfx8" | grep -o 'Vagas disponíveis[^0-9]*[0-9]*'
Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0
```

**Esperado:** em E1 o painel de Vagas disponíveis **iguala** o `availableSeats` da API; em E3
(cancelado) é **0**. **Obtido:** E1 painel = **0** = API `availableSeats` = **0**; E3 = **0**.
Confere.

---

## F8-C5 — Os seis números batem com o estado dos ingressos no fim do fluxo

**Veredito: APROVADO**

```
--- evento evt_q2rxgp ---
data-painel="confirmados">3
data-painel="pendentes">0
data-painel="check-ins">1
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 350,00
data-painel="estornados">0
  status   | count
-----------+-------
 confirmed |     3

--- evento evt_gmnfx8 ---
data-painel="confirmados">0
data-painel="pendentes">0
data-painel="check-ins">0
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 0,00
data-painel="estornados">1
  status  | count
----------+-------
 refunded |     1

--- evento evt_9sm4fy ---
data-painel="confirmados">5
data-painel="pendentes">0
data-painel="check-ins">0
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 50,00
data-painel="estornados">0
  status   | count
-----------+-------
 confirmed |     5
```

**Esperado:** por evento, os seis números do painel conferem com as contagens reais (E1 passo 10:
Confirmados 3, Pendentes 0, Check-ins 1, Vagas 0, Receita R$ 350,00, Estornados 0; E3 passo 14:
0/0/0/0/R$ 0,00/1; E4 passo 15: Confirmados 5, Vagas 0). **Obtido:** exatamente isso nos três eventos
(E4 = `evt_9sm4fy`: 5 confirmados, Vagas 0, Receita R$ 50,00 consistente com 5 × R$ 10,00). Confere.

---

## X15 — O painel aparece na mesma página de gestão, para o dono

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_q2rxgp" | grep -c 'Confirmados'
1

# os seis rótulos do painel, na página de gestão:
<dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3
<dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0
<dt>Check-ins</dt><dd class="numero" data-painel="check-ins">1
<dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0
<dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00
<dt>Estornados</dt><dd class="numero" data-painel="estornados">0

# a MESMA página também traz edição e check-in (R04):
action="/organizador/eventos/evt_q2rxgp/check-in"
action="/organizador/eventos/evt_q2rxgp/editar"
```

**Esperado:** o painel (os seis rótulos) aparece na **mesma** página da edição/check-in (R04), para o
organizador dono. **Obtido:** os seis rótulos estão na página de gestão do dono, junto dos formulários
de editar e check-in. Confere.

---

## X16 — Três compras de R$ 100, R$ 100 e R$ 150 → Confirmados 3 e Receita R$ 350,00

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_q2rxgp" \
    | grep -o 'data-painel="confirmados">[^<]*\|data-painel="receita">[^<]*'
data-painel="confirmados">3
data-painel="receita">R$ 350,00
```

**Esperado:** Confirmados **3** e Receita **R$ 350,00**. **Obtido:** 3 e R$ 350,00. Confere.

---

## X17 — No evento cancelado: Estornados = confirmados de antes e Vagas 0

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_gmnfx8" | grep -o 'data-painel="[^"]*">[^<]*'
data-painel="confirmados">0
data-painel="pendentes">0
data-painel="check-ins">0
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 0,00
data-painel="estornados">1
```

**Esperado:** Estornados igual ao número de confirmados que E3 tinha antes de cancelar (**1**); Vagas
disponíveis **0**; Confirmados 0 e Receita R$ 0,00. **Obtido:** Estornados 1, Vagas 0, Confirmados 0,
Receita R$ 0,00. Confere (o `refunded` de `evt_gmnfx8` no banco é 1).

---

## X18 — O organizador B não vê nenhum número do painel de um evento de A

**Veredito: APROVADO**

URL direta:

```
$ curl -s -b /tmp/catraca-f8-cookB.txt ".../organizador/eventos/evt_q2rxgp" -w '%{http_code}'
HTTP 404

$ curl -s -b /tmp/catraca-f8-cookB.txt ".../organizador/eventos/evt_q2rxgp" | grep -c 'Confirmados'
0
$ curl -s -b /tmp/catraca-f8-cookB.txt ".../organizador/eventos/evt_q2rxgp" | grep -c 'E1 - Jazz no Porão'
0
$ grep -c 'data-painel' <corpo da resposta de B>
0
# tamanho do corpo da resposta de B: 873 bytes (página "Não encontrado · Catraca")
```

Lista da área de organizador (`/organizador` → redireciona a `/organizador/eventos`):

```
# B
$ curl -sL -b /tmp/catraca-f8-cookB.txt ".../organizador" | grep -c 'E1 - Jazz no Porão'
0
$ curl -sL -b /tmp/catraca-f8-cookB.txt ".../organizador" | grep -c 'Confirmados'
0

# controle: A vê o próprio evento na lista
$ curl -sL -b /tmp/catraca-f8-cookA.txt ".../organizador" | grep -c 'E1 - Jazz no Porão'
1
```

**Esperado:** nem pela lista da área de organizador nem pela URL direta B vê números (ou nome) do
evento de A. **Obtido:** a URL direta responde **404**; o corpo não contém "Confirmados" (0), nem o
nome do evento (0), nem qualquer `data-painel` (0); a lista de B também não traz o evento de A,
enquanto a lista de A traz (controle = 1). Confere.

---

## Resumo

| Item | Veredito |
|---|---|
| F8-C1 — Confirmados inclui check-ins; Check-ins conta confirmados com check-in | APROVADO |
| F8-C2 — Receita pelo preço de cada compra (não o atual) | APROVADO |
| F8-C3 — Estornados separado de Confirmados/Receita | APROVADO |
| F8-C4 — Vagas = R05, zero em cancelado | APROVADO |
| F8-C5 — Os seis números no fim do fluxo | APROVADO |
| X15 (E15) — Painel na página de gestão do dono | APROVADO |
| X16 (E16) — Confirmados 3 / Receita R$ 350,00 | APROVADO |
| X17 (E17) — Estornados e Vagas 0 no cancelado | APROVADO |
| X18 (E18) — B não vê o painel de A | APROVADO |

**Aprovados: 9 / Reprovados: 0.** Teste da feature: **14 passed**.

**Itens que não pude executar:** nenhum — os nove itens do contrato foram executados com comando real
contra o produto no ar, e todos os comandos do "Estado de partida" (caminho manual) rodaram até o
fim.

**Observações honestas:**

- Os gates completos do projeto (lint + suíte inteira) não foram rodados por mim — a avaliação foca o
  contrato de F8; os gates do projeto são responsabilidade do coordenador e são registrados fora deste
  relatório.
- Nenhum item de TEMPO reprovou, então não houve repetição de item isolado por carga.
- A formatação "R$ 350,00" veio no formato esperado pelo contrato, sem necessidade de ajustar o `grep`.
- O painel expõe marcadores estáveis `data-painel="confirmados|pendentes|check-ins|vagas-disponiveis|receita|estornados"`,
  o que tornou a extração dos seis números inequívoca.
