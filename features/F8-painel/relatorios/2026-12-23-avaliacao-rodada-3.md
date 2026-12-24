# Relatório de avaliação — F8 Painel do evento (rodada 3)

- **Data:** 2026-12-23 23:45 UTC
- **Commit avaliado:** `618c5461f9d7d528126ebc241c06d8a6d50d5bad` (`git -C .worktrees/avaliacao-f8 rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash

## Como este relatório foi produzido

Avaliação de contexto vazio: o contrato `features/F8-painel/contrato.md` foi executado como um
estranho — comandos na ordem, sem pular, trocando apenas as portas do worktree pelas do contrato
(o contrato usa `localhost:8000`; este worktree sobe em `WEB_PORT=8118` / `GATEWAY_PORTA=8218` /
`DB_PORT=5518`, projeto `catraca-av8`). Nada foi corrigido, nenhum código de produto foi tocado.
Toda a saída abaixo é a saída real dos comandos.

Ambiente desta avaliação:

```
cd .worktrees/avaliacao-f8 && WEB_PORT=8118 GATEWAY_PORTA=8218 DB_PORT=5518 \
  COMPOSE_PROJECT_NAME=catraca-av8 GATEWAY_SPEED=normal docker compose up -d --build --wait
```

Containers no ar: `catraca-av8-app-1`, `catraca-av8-db-1`, `catraca-av8-gateway-1` (todos *healthy*);
`GET /saude` = 200, vitrine = 200, gateway `GET /cobrancas` = 200.

**Contexto de gates (não desta avaliação):** os gates do projeto (lint + suíte completa) foram
rodados pelo **coordenador neste mesmo commit** — lint limpo e 151 testes passaram. Este número é
registrado como contexto, não foi produzido por mim.

### Estado de partida (caminho manual do contrato)

Rodei o "Caminho manual — exatamente o estado deste contrato" em um subprocesso (nada exportado para
a sessão do shell, por segurança contra vazamento entre avaliadores). Saída do setup:

```
E1=evt_2yruay C1=958GZVJF E3=evt_3chdh9 E4=evt_8c3j64 E_FRESCO=evt_ghuakf CF=7Z52AXFT
```

Cookies em `/tmp/catraca-f8-cookA.txt`, `/tmp/catraca-f8-cookB.txt`, `/tmp/catraca-f8-participante.txt`;
chave de parceiro `catraca-parceiro-local`. Conferência do estado inicial no banco (antes dos itens):

```
 evento_id  |  status   | count | receita_conf | com_checkin
------------+-----------+-------+--------------+-------------
 evt_2yruay | confirmed |     3 |        35000 |           1
 evt_3chdh9 | refunded  |     1 |              |           0
 evt_8c3j64 | confirmed |     5 |         5000 |           0
 evt_ghuakf | confirmed |     2 |        20000 |           0
(4 rows)
```

### Teste automatizado da feature

```
$ WEB_PORT=8118 ... COMPOSE_PROJECT_NAME=catraca-av8 docker compose --profile testes run --rm \
    --no-deps testes pytest -q -p no:cacheprovider /testes/test_f8_painel.py
..............                                                           [100%]
14 passed in 16.36s
```

---

## F8-C1 — Confirmados inclui os check-ins; Check-ins conta só confirmados com check-in

**Veredito: APROVADO**

Ingresso novo: `$E_FRESCO` = `evt_ghuakf` (2 confirmados, 0 check-ins), `CF` = `7Z52AXFT`.

Check-in do `CF` em `E_FRESCO` (espera a transição 0→1):

```
$ curl -s -b /tmp/catraca-f8-cookA.txt -X POST \
    "http://localhost:8118/organizador/eventos/evt_ghuakf/check-in" -d "codigo=7Z52AXFT" -D -
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_ghuakf?checkin=Entrada+liberada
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
Check-ins = 1. **Obtido:** Confirmados **2** (inalterado, o check-in não sai da conta), Check-ins
**0 → 1**, banco `confirmed 2 / com_checkin 1`. Confere.

---

## F8-C2 — Receita pelo preço de cada compra, não o preço atual

**Veredito: APROVADO**

Evento `E1` = `evt_2yruay` (três confirmados de R$ 100,00, R$ 100,00 e R$ 150,00; o preço foi
alterado entre as compras).

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_2yruay" | grep -o 'Receita[^0-9]*R\$ [0-9.,]*'
Receita</dt><dd class="numero" data-painel="receita">R$ 350,00

$ ... psql ... "select sum(preco_centavos) from ingressos where evento_id='evt_2yruay' and status='confirmed';"
  sum
-------
 35000
(1 row)
```

**Esperado:** painel **Receita R$ 350,00**; soma no banco **35000** centavos (não o preço atual — R$
150 — vezes 3 = R$ 450). **Obtido:** R$ 350,00 / 35000. Confere. (O `grep` do contrato casou sem
ajuste.)

---

## F8-C3 — Estornados conta `refunded` e não entra em Confirmados nem Receita

**Veredito: APROVADO**

Evento `E3` = `evt_3chdh9` (cancelado).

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

**Esperado:** Estornados = número de `refunded` (1); Confirmados 0 e Receita R$ 0,00. **Obtido:**
Estornados 1, Confirmados 0, Receita R$ 0,00; banco `refunded 1`. Confere.

---

## F8-C4 — Vagas disponíveis é o número de R05, zero em cancelado

**Veredito: APROVADO**

```
# E1 (evt_2yruay) — painel
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_2yruay" | grep -o 'Vagas disponíveis[^0-9]*[0-9]*'
Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0

# E1 — availableSeats da API de parceiros
$ curl -s -H "X-Api-Key: catraca-parceiro-local" ".../api/partner/events" | jq -c --arg e "evt_2yruay" 'map(select(.id==$e)) | .[0].availableSeats'
0

# E3 (evt_3chdh9, cancelado) — painel
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_3chdh9" | grep -o 'Vagas disponíveis[^0-9]*[0-9]*'
Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0
```

**Esperado:** em E1 o painel de Vagas **iguala** o `availableSeats` da API; em E3 (cancelado) é **0**.
**Obtido:** E1 painel = **0** = API `availableSeats` = **0**; E3 = **0**. Confere.

---

## F8-C5 — Os seis números batem com o estado dos ingressos no fim do fluxo

**Veredito: APROVADO**

```
--- evento evt_2yruay ---
 data-painel="confirmados">3
 data-painel="pendentes">0
 data-painel="check-ins">1
 data-painel="vagas-disponiveis">0
 data-painel="receita">R$ 350,00
 data-painel="estornados">0
  status   | count
-----------+-------
 confirmed |     3

--- evento evt_3chdh9 ---
 data-painel="confirmados">0
 data-painel="pendentes">0
 data-painel="check-ins">0
 data-painel="vagas-disponiveis">0
 data-painel="receita">R$ 0,00
 data-painel="estornados">1
  status  | count
----------+-------
 refunded |     1

--- evento evt_8c3j64 ---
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

**Esperado:** E1 (passo 10): Confirmados 3, Pendentes 0, Check-ins 1, Vagas 0, Receita R$ 350,00,
Estornados 0; E3 (passo 14): 0/0/0/0/R$ 0,00/1; E4 (passo 15): Confirmados 5, Vagas 0. **Obtido:**
exatamente isso nos três eventos (E4 de `evt_8c3j64`, 5 confirmados, Vagas 0, Receita R$ 50,00
consistente com 5×R$ 10,00). Confere.

---

## X15 — O painel aparece na mesma página de gestão, para o dono

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_2yruay" | grep -c 'Confirmados'
1

# os seis rótulos do painel, na página de gestão:
<dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3
<dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0
<dt>Check-ins</dt><dd class="numero" data-painel="check-ins">1
<dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0
<dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00
<dt>Estornados</dt><dd class="numero" data-painel="estornados">0

# a MESMA página também traz edição e check-in (R04):
action="/organizador/eventos/evt_2yruay/check-in"
action="/organizador/eventos/evt_2yruay/editar"
```

**Esperado:** o painel (os seis rótulos) aparece na mesma página da edição/check-in (R04), para o
organizador dono. **Obtido:** os seis rótulos estão na página de gestão do dono, junto dos formulários
de editar e check-in. Confere.

---

## X16 — Três compras de R$ 100, R$ 100 e R$ 150 → Confirmados 3 e Receita R$ 350,00

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_2yruay" | grep -o 'data-painel="confirmados">[^<]*\|data-painel="receita">[^<]*'
data-painel="confirmados">3
data-painel="receita">R$ 350,00
```

**Esperado:** Confirmados **3** e Receita **R$ 350,00**. **Obtido:** 3 e R$ 350,00. Confere.

---

## X17 — No evento cancelado: Estornados = confirmados de antes e Vagas 0

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookA.txt ".../organizador/eventos/evt_3chdh9" | grep -o 'data-painel="estornados">[^<]*\|...'
data-painel="confirmados">0
data-painel="vagas-disponiveis">0
data-painel="receita">R$ 0,00
data-painel="estornados">1
```

**Esperado:** Estornados = número de confirmados que E3 tinha antes de cancelar (**1**); Vagas 0;
Confirmados 0; Receita R$ 0,00. **Obtido:** Estornados 1, Vagas 0, Confirmados 0, Receita R$ 0,00.
Confere (o `refunded` de `evt_3chdh9` no banco é 1).

---

## X18 — O organizador B não vê nenhum número do painel de um evento de A

**Veredito: APROVADO**

```
$ curl -s -b /tmp/catraca-f8-cookB.txt ".../organizador/eventos/evt_2yruay" -w '%{http_code}'
HTTP 404

$ curl -s -b /tmp/catraca-f8-cookB.txt ".../organizador/eventos/evt_2yruay" | grep -c 'Confirmados'
0
$ curl -s -b /tmp/catraca-f8-cookB.txt ".../organizador/eventos/evt_2yruay" | grep -c 'E1 - Jazz no Porão'
0
$ grep -c 'data-painel' <corpo da resposta de B>
0
# tamanho do corpo da resposta de B: 873 bytes (página 404; nenhum número do painel)
```

**Esperado:** nem pela lista nem pela URL direta B vê números (ou nome) do evento de A. **Obtido:** a
URL direta responde **404**; o corpo não contém "Confirmados" (0), nem o nome do evento (0), nem
qualquer `data-painel` (0). Confere.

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

**Itens que não pude executar:** nenhum — todos os nove itens do contrato foram executados com
comando real contra o produto no ar, e todos os comandos do "Estado de partida" (caminho manual)
rodaram até o fim.

**Observações honestas:**

- Os gates completos do projeto (lint + 151 testes) não foram rodados por mim — oito avaliadores
  simultâneos derrubariam a máquina; foram rodados pelo **coordenador neste mesmo commit** e são
  registrados só como contexto.
- A formatação "R$ 350,00" veio no formato esperado pelo contrato, sem necessidade de ajustar o
  `grep`.
- O painel expõe marcadores estáveis `data-painel="confirmados|pendentes|check-ins|vagas-disponiveis|receita|estornados"`,
  o que tornou a extração dos seis números inequívoca.
