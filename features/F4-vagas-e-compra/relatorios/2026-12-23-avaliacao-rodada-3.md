# Relatório de avaliação — F4 (Vagas, compra na vitrine e Meus ingressos) — rodada 3

- **Data:** 2026-12-23 (execução entre 23:51 e 23:56 UTC)
- **Commit avaliado:** `48dacb5e79d78f8b0e1f1b26b6e3cfa2f0f91895`
  (`git -C .worktrees/avaliacao-f4 rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash
- **Contrato avaliado:** `features/F4-vagas-e-compra/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f4`, projeto compose `catraca-av4`, produto em
  `http://localhost:8114`, gateway em `http://localhost:8214`, banco em `localhost:5514`.
  Onde o contrato usa `$WEB`/`$API`/`$GW`, usei essas portas; a chave de parceiro é a da seed.
- **Contexto de terceiro (NÃO fui eu):** o coordenador rodou os gates do projeto (lint limpo +
  151 testes) no commit `618c546`. Registro isso como informação de terceiro; nesta avaliação
  rodei apenas a suíte da feature e o `test_concorrencia.py`, como o contrato manda, e **não**
  rodei `./scripts/gates.sh`.

## Resumo

Os **14 itens** do contrato (F4-C1…F4-C6 e X02, X03, X04, X05, X07, X09, X12, X16) foram
executados na ordem e **todos os 14 passaram** — nenhum reprovado. A prova de R07 (o coração da
feature) foi feita de verdade, com processos concorrentes: a rajada manual de 30 `curl`
simultâneos produziu `5×202` e `25×409`, com `5` linhas no banco, e a repetição em evento novo
deu o mesmo resultado; o `test_concorrencia.py` passou as 3 rodadas internas. A suíte da feature
(`test_f4_vagas_e_compra.py`) passou **15 passed**.

Duas observações de **contrato** (não são defeito da feature), na última seção: o comando do
**X09** como está escrito imprime vazio (a mensagem do check-in vai no cabeçalho `Location` de um
`303`, então o `curl -s … ` sem `-L` não mostra nada); e o `sleep 11` do X12 fica no limite do
callback lento do cartão `0004`.

O comando do **F4-C5** agora chama a **função do produto** (`vagas_disponiveis`) em vez de reescrever
a conta em SQL — como a rodada anterior pedia — e devolve `0` corretamente.

---

## F4-C1 — Compra na vitrine nasce `pending`, ocupa vaga e aparece em "Meus ingressos" — **APROVADO**

Comando (adaptado só nas portas):

```
E1=$(novo_evento 2 100.00 "Jazz no Porão")          # evt_jzb76b
curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E1/compras" \
  --data-urlencode 'cartao=4000000000000003' -o /dev/null -w '%{http_code} %{redirect_url}\n'
psql_catraca "select id,codigo,status,preco_centavos from ingressos where evento_id='$E1';"
curl -s -b /tmp/catraca-f4-part.txt "$WEB/meus-ingressos" | grep -Eo 'Jazz no Porão|Pendente|[A-Z0-9]{8}' | sort -u
```

Saída real:

```
E1=evt_jzb76b
303 http://localhost:8114/meus-ingressos?recado=Compra+registrada.+O+pagamento+est%C3%A1+sendo+processado.
     id     |  codigo  | status  | preco_centavos
------------+----------+---------+----------------
 tkt_ry6jgd | TQR5MD2V | pending |          10000
(1 row)

Jazz no Porão
Pendente
TQR5MD2V
```

**Esperado x obtido:** `303` para `/meus-ingressos` (ok); ingresso `pending`, código de 8 caracteres
(`TQR5MD2V`), `10000` centavos (ok); "Meus ingressos" mostra o nome do evento, o rótulo `Pendente` e o
mesmo código (ok). (R05, R06, R09)

---

## F4-C2 — Pendente ocupa; recusa libera; aprovação mantém — **APROVADO**

```
E2=$(novo_evento 1 10.00 "Vaga Unica")              # evt_2cnkb8
T=$(compra_api $E2 4000000000000002)               # tkt_55r5r8  (recusa)
sleep 6 ; status_ticket $T                          # declined
psql_catraca "select count(*) ... status in ('pending','confirmed');"   # 0
T2=$(compra_api $E2 4000000000000001)              # tkt_p8zfw4  (aprova)
sleep 6 ; status_ticket $T2                         # confirmed
psql_catraca "select count(*) ... status in ('pending','confirmed');"   # 1
```

Saída real:

```
E2=evt_2cnkb8
T(recusa)=tkt_55r5r8
status_recusa=declined
 count
-------
     0
(1 row)

T2(aprovacao)=tkt_p8zfw4
status_aprovacao=confirmed
 count
-------
     1
(1 row)
```

**Esperado x obtido:** após a recusa as vagas ocupadas voltam a `0`; após a aprovação ficam `1`.
(ok) (R05, R06, R08)

---

## F4-C3 — Evento esgotado exibe "Ingressos esgotados" na vitrine — **APROVADO**

```
E3=$(novo_evento 1 10.00 "Ultima Vaga")             # evt_75z22d
T=$(compra_api $E3 4000000000000001); sleep 6       # ocupa a única vaga
curl -s "$WEB/" | grep -c 'Ingressos esgotados'     # ≥1
curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E3/compras" \
  --data-urlencode 'cartao=4000000000000001' -o /dev/null -w '%{http_code}\n'   # 409
```

Saída real:

```
E3=evt_75z22d
T=tkt_zb9thc
esgotados_count=2
http=409
```

**Esperado x obtido:** a vitrine traz `Ingressos esgotados` (contagem `2`, ≥1) e a tentativa de compra
recebe `409`. (ok) (R07)

---

## F4-C4 — 30 compras simultâneas num evento de lotação 5: 5 sucessos e 25 recusas — **APROVADO**

### Parte 1 — a rajada real pela API (30 processos concorrentes)

```
E4=$(novo_evento 5 10.00 "Carga")                   # evt_4cbyhc
seq 30 | xargs -P 30 -I{} curl -s -o /dev/null -w "%{http_code}\n" \
  -X POST "$API/api/partner/events/$E4/purchases" -H "X-Api-Key: <chave>" \
  -H 'Content-Type: application/json' \
  -d '{"buyerEmail":"carga{}@example.com","cardNumber":"4000000000000001"}' | sort | uniq -c
psql_catraca "select count(*) ... status in ('pending','confirmed');"
```

Saída real (rajada nº 1 e repetição em evento novo):

```
E4=evt_4cbyhc
      5 202
     25 409
 count
-------
     5
(1 row)

--- 2a rajada em evento novo (repetição) ---
E4b=evt_vyxbg7
      5 202
     25 409
 count
-------
     5
(1 row)
```

Exatamente `5×202` e `25×409`; banco com `5` ocupadas; repetição idêntica. **Ocupadas nunca passaram
da lotação.** (R05, R07)

### Parte 2 — `test_concorrencia.py` (3 rodadas internas, cada uma num evento novo de lotação 5)

```
docker compose --profile testes run --rm --no-deps testes \
  pytest -v -p no:cacheprovider /testes/test_concorrencia.py
```

Saída real:

```
test_concorrencia.py::test_f4_c4_rajada_de_30_compras_para_5_vagas PASSED [100%]

============================== 1 passed in 7.80s ===============================
```

(É **1 teste** que faz **3 rodadas** internas — `RODADAS = 3` em `tests/test_concorrencia.py` —, cada
uma afirmando 5 sucessos, 25 recusas, 5 linhas criadas e 5 vagas ocupadas. Verde.)

---

## F4-C5 — Evento cancelado tem `vagas_disponiveis = 0` — **APROVADO**

```
E5=$(novo_evento 5 10.00 "Vai Cancelar")            # evt_8zmm9h
curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$E5/cancelar" -o /dev/null
psql_catraca "select status from eventos where id='$E5';"
docker compose exec -T app python3 -c "
from catraca.db import conexao
from catraca.features.eventos.servico import carregar_evento
from catraca.features.compra.inventario import vagas_disponiveis
with conexao() as conn:
    print(vagas_disponiveis(conn, carregar_evento(conn, '$E5')))
"
```

Saída real:

```
E5=evt_8zmm9h
  status
-----------
 cancelled
(1 row)

0
```

**Esperado x obtido:** evento `cancelled` e a **mesma função do produto** (`vagas_disponiveis`)
devolve `0` (e não `5`, que seria a conta `lotação − ocupadas`). (ok) (R05, R11)

---

## F4-C6 — O preço gravado no ingresso é o vigente no momento da compra — **APROVADO**

```
E6=$(novo_evento 5 100.00 "Preco Vigente")          # evt_zt24fp
compra_api $E6 4000000000000001 >/dev/null          # grava 10000
# editar preço para 150.00 ...
compra_api $E6 4000000000000001 >/dev/null          # grava 15000
psql_catraca "select preco_centavos from ingressos where evento_id='$E6' order by criado_em;"
```

Saída real:

```
E6=evt_zt24fp
 preco_centavos
----------------
          10000
          15000
(2 rows)
```

**Esperado x obtido:** a primeira compra grava `10000` e a segunda `15000`; a mudança de preço não
reescreveu a compra anterior. (ok) (R03)

---

## X02 — E02 F1→F4 (publicar torna comprável com o preço/lotação cadastrados) — **APROVADO**

```
E7=$(novo_evento 2 100.00 "Jazz X02")               # evt_nruf8a
vagas_livres $E7                                    # 2
T=$(compra_api $E7 4000000000000001)
psql_catraca "select preco_centavos from ingressos where id='$T';"   # 10000
```

Saída real:

```
E7=evt_nruf8a
availableSeats=2
T=tkt_apfu5s
 preco_centavos
----------------
          10000
(1 row)
```

**Esperado x obtido:** `availableSeats` = lotação (`2`); o preço gravado na primeira compra é o do
cadastro (`10000`). (ok) (R02, R03, R06)

---

## X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" só do comprador) — **APROVADO**

```
E8=$(novo_evento 3 10.00 "Jazz X03")                # evt_cwc66z
curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E8/compras" --data-urlencode 'cartao=4000000000000001' -o /dev/null
curl -s -b /tmp/catraca-f4-part.txt "$WEB/meus-ingressos" | grep -c 'Jazz X03'    # ≥1
# outro participante (Zoe / zoe@example.com)
curl -s -b /tmp/catraca-f4-outro.txt "$WEB/meus-ingressos" | grep -c 'Jazz X03'   # 0
```

Saída real:

```
E8=evt_cwc66z
part_ve=1
outro_ve=0
```

**Esperado x obtido:** aparece para quem comprou (`1`) e **não** para o outro participante (`0`).
(ok) (R09)

---

## X04 — E04 F4→F3 (gateway recebe a solicitação logo após a compra) — **APROVADO**

```
E9=$(novo_evento 5 10.00 "Jazz X04")                # evt_zvgp52
T=$(compra_api $E9 4000000000000003)                # callback lento: ainda pending
psql_catraca "select status,referencia_pagamento from ingressos where id='$T';"
```

Saída real:

```
E9=evt_zvgp52
T=tkt_evnk32
 status  | referencia_pagamento
---------+----------------------
 pending | cob_9phrbbhy
(1 row)
```

**Esperado x obtido:** logo após a compra o ingresso está `pending` e `referencia_pagamento` **não é
nulo** (`cob_9phrbbhy`) — o produto obteve a referência, provando que o gateway foi acionado.
(ok) (R06)

---

## X05 — E05 F3→F4 (aprovado vira `confirmed` em até 5 s e conta em Confirmados) — **APROVADO**

```
E10=$(novo_evento 5 100.00 "Jazz X05")              # evt_pqg68e
INICIO=$(date +%s%N)                                # o teto conta da COMPRA
T=$(compra_api $E10 4000000000000001)               # tkt_bkyy9s
espera_status $T confirmed 6 >/dev/null
echo "gastou $(( ($(date +%s%N) - INICIO) / 1000000 )) ms"   # <= 5000
psql_catraca "select count(*) ... status='confirmed';"        # 1
curl -s -b /tmp/catraca-f4-orgA.txt "$WEB/organizador/eventos/$E10" | grep -i 'confirmados'
```

Saída real:

```
E10=evt_pqg68e
T=tkt_bkyy9s
gastou 2747 ms
 count
-------
     1
(1 row)

painel=      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">1</dd></div>
```

**Esperado x obtido:** com o final `0001`, o ingresso transicionou `pending → confirmed` e o tempo
medido da compra até a transição foi **2 747 ms ≤ 5 000 ms**; conta em Confirmados (`1`). (ok)
(R08, R12)

> Observação: o atraso do gateway é sorteado (2–4,5 s para o `0001`), então este é **um** sorteio;
> passou com margem folgada (~2,25 s abaixo do teto).

---

## X07 — E07 F4→F5 (compra pela API consome uma vaga) — **APROVADO**

```
E11=$(novo_evento 3 10.00 "Jazz X07")               # evt_a8v2vz
echo "antes: $(vagas_livres $E11)"                  # 3
compra_api $E11 4000000000000001 >/dev/null
echo "depois: $(vagas_livres $E11)"                 # 2
```

Saída real:

```
E11=evt_a8v2vz
antes=3
depois=2
```

**Esperado x obtido:** a listagem seguinte tem `availableSeats` uma unidade menor (`3 → 2`). (ok)
(R05, R06)

---

## X09 — E09 F4→F6 (o código de "Meus ingressos" é o que o check-in aceita; não vale em outro evento) — **APROVADO**

O comando **como o contrato o escreve** (um `curl` sem `-L` e sem ler o cabeçalho) **imprime vazio**,
porque a rota do check-in responde `303` e a mensagem vai no `Location`:

```
E12=evt_7fwvch
C=E63GFGZU
EB=evt_tbxykh
checkin_X09=
checkin_EB=
```

Para **ver a mensagem** (o que o critério cobra) repeti com outro ingresso e capturei o cabeçalho
(`curl … -D /tmp/av4/h1.txt -L` — observe que o `-L` sozinho esbarra no `405` porque `-X POST` força
POST no redirect; a prova está no `Location`):

```
EX1=evt_7zhsg6
C1=SFVWYETB
--- check-in no evento dono ---
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_7zhsg6?checkin=Entrada+liberada
--- mesmo codigo (SFVWYETB) no check-in de EX2 ---
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_bykkcf?checkin=Ingresso+inv%C3%A1lido+para+este+evento
```

E o primeiro check-in **de fato gravou** (a entrada foi liberada):

```
     id     |  codigo  |  status   |          check_in_em
------------+----------+-----------+-------------------------------
 tkt_47b4s4 | E63GFGZU | confirmed | 2026-12-23 23:54:00.510819+00
```

**Esperado x obtido:** o mesmo código exibido em "Meus ingressos" libera a entrada no evento dele
(`Entrada liberada`) e é recusado no check-in de outro evento (`Ingresso inválido para este evento`).
**Comportamento verificado**; o comando do contrato só não *mostra* a mensagem. (R09, R10)

---

## X12 — E12 F4→F7 (o cancelamento transiciona exatamente os ingressos que F4 criou) — **APROVADO**

```
E13=$(novo_evento 5 10.00 "Jazz X12")               # evt_dwgqhx
A=$(compra_api $E13 4000000000000001); sleep 6      # confirmed
B=$(compra_api $E13 4000000000000004)               # pending (callback lento/recusa)
D=$(compra_api $E13 4000000000000002); sleep 6      # declined
curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$E13/cancelar" -o /dev/null
sleep 11
for T in $A $B $D; do echo "$T -> $(status_ticket $T)"; done   # refunded / cancelled / declined
```

Saída real:

```
E13=evt_dwgqhx
A=tkt_d692pj
B=tkt_nb9whd
D=tkt_w6wrum
antes_cancelar: A=confirmed B=pending D=declined
tkt_d692pj -> refunded
tkt_nb9whd -> cancelled
tkt_w6wrum -> declined
     id     |  status
------------+-----------
 tkt_d692pj | refunded
 tkt_nb9whd | cancelled
 tkt_w6wrum | declined
(3 rows)
```

**Esperado x obtido:** `confirmed → refunded`, `pending → cancelled`, `declined` **não muda**. (ok)
(R11)

---

## X16 — E16 F4→F8 (Confirmados 3 e Receita R$ 350,00 após três compras confirmadas) — **APROVADO**

```
E14=$(novo_evento 5 100.00 "Jazz X16")              # evt_m2arry
for i in 1 2; do compra_api $E14 4000000000000001 >/dev/null; done   # 2 x R$ 100,00
# editar preço para 150.00 ...
compra_api $E14 4000000000000001 >/dev/null         # R$ 150,00 (preço novo)
sleep 6
curl -s -b /tmp/catraca-f4-orgA.txt "$WEB/organizador/eventos/$E14" | grep -Ei 'confirmados|receita'
```

Saída real:

```
E14=evt_m2arry
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00</dd></div>
  status   | preco_centavos
-----------+----------------
 confirmed |          10000
 confirmed |          10000
 confirmed |          15000
(3 rows)
```

**Esperado x obtido:** painel com Confirmados `3` e Receita `R$ 350,00` (100 + 100 + 150, preço
vigente por compra). (ok) (R03, R12)

---

## Suíte da feature

```
docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes/test_f4_vagas_e_compra.py
```

Saída real:

```
...............                                                          [100%]
15 passed in 22.34s
```

(`test_f4_vagas_e_compra.py` tem 15 funções de teste no commit avaliado; todas passaram. O
`test_concorrencia.py`, rodado à parte no F4-C4, somou `1 passed`.)

---

## Observações de contrato (não são defeito da feature)

1. **X09 — o comando não mostra a mensagem.** O `curl … -X POST "$WEB/organizador/eventos/$E12/check-in"`
   sem `-L`/sem ler o `Location` imprime vazio: a rota responde `303` e a mensagem viaja no
   cabeçalho `Location` (`?checkin=Entrada+liberada`). Para conferir o esperado é preciso capturar o
   cabeçalho (`-D -`). Pior: `curl -L` junto com `-X POST` força POST no destino e o destino devolve
   `405`, então nem seguir o redirect "cru" funciona. Vale reescrever o item para ler o `Location`.
2. **X12 — `sleep 11` no limite.** O callback lento do cartão `0004` é sorteado em 30–40 s; a
   verificação do status acontece a ~23 s da criação do `B`, então `B` está `pending` (correto: o
   cancelamento o leva a `cancelled`). Passa, mas o item depende de `B` ainda não ter recebido o
   callback; é uma folga pequena.

## Encerramento do ambiente

O ambiente foi derrubado ao fim com `COMPOSE_PROJECT_NAME=catraca-av4 docker compose down -v`
(nenhum container do projeto `catraca-av4` restou). Nada foi commitado.
