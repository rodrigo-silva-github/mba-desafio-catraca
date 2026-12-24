# Relatório de avaliação — F4 (Vagas, compra na vitrine e Meus ingressos) — rodada 4

- **Data:** 2026-12-24
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52`
  (`git rev-parse HEAD` executado em `.worktrees/avaliacao-f4`, branch `avaliacao/f4-rodada-4`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash
- **Contrato avaliado:** `features/F4-vagas-e-compra/contrato.md`
- **Spec avaliada:** `features/F4-vagas-e-compra/spec.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f4`, projeto compose `catraca-av-f4`, produto em
  `http://localhost:8114`, gateway em `http://localhost:8214`, banco em `localhost:5514`.
  Onde o contrato usa `$WEB`/`$API`/`$GW`, usei essas portas; a chave de parceiro é a da seed
  (`X-Api-Key: $KEY`).

## Resumo

Os **15 itens** do contrato (F4-C1…F4-C6 e X02, X03, X04, X05, X07, X09, X12, X16, X19) foram
executados na ordem. Resultado: **todos os 15 passam no sentido do critério; 0 defeitos de
feature**. Há **uma ressalva de contrato no X19**: o comando, na posição em que está, **não
confere**, porque o evento `$E10` que ele reusa foi deixado pelo X05 em lotação `5` com uma única
compra confirmada — não na lotação `3` com uma confirmada e uma pendente que o item assume. Verifiquei
o **sentido** do X19 num evento novo e adequado (criado com o helper `novo_evento` do próprio
contrato) e ele confere: `400` na lotação abaixo do ocupado, `303` na lotação igual, lotação final
correta. Registro a ressalva abaixo, **sem corrigir nada** (ADR 0004).

Prova de R07 feita de verdade com processos concorrentes: a rajada manual de 30 `curl` simultâneos
deu `5×202` e `25×409`, com `5` linhas no banco, e repetiu idêntico em evento novo; o
`test_concorrencia.py` passou. Os gates do projeto (lint + suíte completa) passaram: **lint limpo +
151 passed**.

Contagem: **15 aprovados** (1 deles — X19 — aprovado no sentido, com ressalva de contrato). **0
reprovados** (nenhum defeito da feature F4).

---

## F4-C1 — Compra na vitrine nasce `pending`, ocupa vaga e aparece em "Meus ingressos" — **APROVADO**

```
E1=evt_t5a7cx
http=303 redirect=http://localhost:8114/meus-ingressos?recado=Compra+registrada.+O+pagamento+est%C3%A1+sendo+processado.
     id     |  codigo  | status  | preco_centavos
------------+----------+---------+----------------
 tkt_g46747 | NDFQFV85 | pending |          10000
(1 row)

Jazz no Porão
NDFQFV85
Pendente
```

**Esperado x obtido:** `303` para `/meus-ingressos` (ok); ingresso `pending`, código de 8 caracteres
(`NDFQFV85`), `10000` centavos (ok); "Meus ingressos" mostra o nome do evento, o rótulo `Pendente` e o
mesmo código (ok). (R05, R06, R09)

---

## F4-C2 — Pendente ocupa; recusa libera; aprovação mantém — **APROVADO**

```
E2=evt_gnvfj3
T(recusa)=tkt_m9m8f9
status_recusa=declined
 count
-------
     0
(1 row)

T2(aprovacao)=tkt_axjhrz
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
E3=evt_qzabgv
T=tkt_8c2vbj
esgotados_count=2
http=409
```

**Esperado x obtido:** a vitrine traz `Ingressos esgotados` (contagem `2`, ≥1) e a tentativa de compra
recebe `409`. (ok) (R07)

---

## F4-C4 — 30 compras simultâneas num evento de lotação 5: 5 sucessos e 25 recusas — **APROVADO**

### Parte 1 — rajada real pela API (30 processos concorrentes)

```
E4=evt_jfezm3
      5 202
     25 409
 count
-------
     5
(1 row)

--- 2a rajada em evento novo (repetição) ---
E4b=evt_zdpn6e
      5 202
     25 409
 count
-------
     5
(1 row)
```

Exatamente `5×202` e `25×409`; banco com `5` ocupadas; repetição idêntica. **As vagas ocupadas nunca
passaram da lotação.** (R05, R07)

### Parte 2 — `test_concorrencia.py`

```
dc --profile testes run --rm --no-deps testes pytest -q -p no:cacheprovider /testes/test_concorrencia.py
.                                                                        [100%]
1 passed in 4.22s
```

(É **1 teste** que faz 3 rodadas internas — `RODADAS = 3` —, cada uma afirmando 5 sucessos, 25 recusas,
5 linhas criadas e 5 vagas ocupadas. Verde.)

---

## F4-C5 — Evento cancelado tem `vagas_disponiveis = 0` — **APROVADO**

```
E5=evt_nu8ufw
cancelar=303
  status
-----------
 cancelled
(1 row)

0
```

O comando chama a **mesma função do produto** (`vagas_disponiveis` de
`catraca.features.compra.inventario`) em vez de reescrever a conta em SQL, e devolve `0` — e não `5`
(que seria a conta `lotação − ocupadas`). (R05, R11)

---

## F4-C6 — O preço gravado no ingresso é o vigente no momento da compra — **APROVADO**

```
E6=evt_39tcen
editar=303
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
E7=evt_277hey
availableSeats=2
T=tkt_q2fyyh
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
E8=evt_kh5xqz
compra=303
part_ve=1
```

O outro participante foi criado e **autenticado de fato** (o `criar-conta` na primeira passagem deixou
`zoe@example.com`; para a prova fiz login com ela e confirmei a identidade na página):

```
login_zoe=303
Zoe autenticada vê Jazz X03? -> 0
identidade na página: Meus ingressos / Sair / Zoe
```

**Esperado x obtido:** aparece para quem comprou (`1`) e **não** para o outro participante (`0`; a Zoé
logada, mostrada como "Zoe"/"Sair", não vê o item). (ok) (R09)

---

## X04 — E04 F4→F3 (gateway recebe a solicitação logo após a compra) — **APROVADO**

```
E9=evt_awpcfm
T=tkt_ddf28m
 status  | referencia_pagamento
---------+----------------------
 pending | cob_vxnpwxvv
(1 row)
```

**Esperado x obtido:** logo após a compra o ingresso está `pending` e `referencia_pagamento` **não é
nulo** (`cob_vxnpwxvv`) — o produto obteve a referência, provando que o gateway foi acionado. (ok) (R06)

---

## X05 — E05 F3→F4 (aprovado vira `confirmed` em até 5 s e conta em Confirmados) — **APROVADO**

Medição pelo **intervalo que o produto persiste** (`resposta_do_gateway_em − criado_em`, os dois
`now()` do relógio do banco), como o item agora manda — não pelo relógio da sondagem:

```
E10=evt_6fgzpe
T=tkt_zk4d2k
--- intervalo persistido pelo produto (ms) ---
  ms
------
 2417
(1 row)

 count
-------
     1
(1 row)

--- painel ---
<div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">1</dd></div>
```

**Esperado x obtido:** com o final `0001`, o ingresso transicionou `pending → confirmed`; o intervalo
gravado pelo produto foi **2 417 ms ≤ 5 000 ms**; conta em Confirmados (`1`). (ok) (R08, R12). Passou
na primeira medição, com ~2,6 s de folga; **não foi preciso repetir** o item.

---

## X07 — E07 F4→F5 (compra pela API consome uma vaga) — **APROVADO**

```
E11=evt_3m3zma
antes=3
depois=2
```

**Esperado x obtido:** a listagem seguinte tem `availableSeats` uma unidade menor (`3 → 2`). (ok)
(R05, R06)

---

## X09 — E09 F4→F6 (o código de "Meus ingressos" é o que o check-in aceita; não vale em outro evento) — **APROVADO**

O contrato deixa a extração do código em aberto (`C=$(psql_catraca "…") # extraia o código`); extraí o
código com `grep -Eo '[A-Z0-9]{8}'` e usei o helper `mensagem_do_checkin` do próprio contrato:

```
E12=evt_gjg58w
C=2Y6DN6UU
EB=evt_ww26e3
checkin_no_dono:
  location=/organizador/eventos/evt_gjg58w?checkin=Entrada+liberada
  -> Entrada liberada
checkin_outro:
  location=/organizador/eventos/evt_ww26e3?checkin=Ingresso+inv%C3%A1lido+para+este+evento
  -> Ingresso inválido para este evento
```

**Esperado x obtido:** o mesmo código exibido em "Meus ingressos" libera a entrada no evento dele
(`Entrada liberada`) e é recusado no check-in de outro evento (`Ingresso inválido para este evento`).
(ok) (R09, R10)

---

## X12 — E12 F4→F7 (o cancelamento transiciona exatamente os ingressos que F4 criou) — **APROVADO**

```
E13=evt_rqbt5u
A=tkt_3zfn7e B=tkt_sggvu5 D=tkt_7ppzw9
antes_cancelar: A=confirmed B=pending D=declined
cancelar=303
tkt_3zfn7e -> refunded
tkt_sggvu5 -> cancelled
tkt_7ppzw9 -> declined
```

**Esperado x obtido:** `confirmed → refunded`, `pending → cancelled`, `declined` **não muda**. (ok)
(R11)

---

## X16 — E16 F4→F8 (Confirmados 3 e Receita R$ 350,00 após três compras confirmadas) — **APROVADO**

```
E14=evt_5xxey2
editar=303
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00</dd></div>
```

**Esperado x obtido:** painel com Confirmados `3` e Receita `R$ 350,00` (100 + 100 + 150, preço
vigente por compra). (ok) (R03, R12)

---

## X19 — E19 F4→F1 (a contagem que F1 usa para recusar a lotação é esta) — **APROVADO NO SENTIDO; RESSALVA DE CONTRATO**

### Como o comando está escrito (contra o `$E10` herdado do X05) — NÃO CONFERE

O `$E10` que o item reusa foi criado pelo X05 com **lotação 5** e recebeu **uma única compra
confirmada** (final `0001`); o item, porém, assume "E10 publicado com lotação 3, uma compra
CONFIRMADA (0001) e uma PENDENTE (0004)". O estado real:

```
--- estado real do E10 herdado do X05 ---
     id     | lotacao | preco_centavos |  status
------------+---------+----------------+-----------
 evt_6fgzpe |       5 |          10000 | published
 count  ->  1          (esperado pelo item: 2)

lotacao1_http=303      (esperado: 400)
lotacao2_http=303
 lotacao
---------
       2
```

Ou seja, o item, **na posição em que está**, produz `count=1` e `303` na lotação 1 — não o `2` e o
`400` que ele cobra —, porque o evento não está no estado que o item descreve. Não consertei nada.

### Sentido do item num evento adequado (criado com o helper `novo_evento` do contrato) — CONFERE

Criei um evento próprio (lotação 3, publicado), uma compra CONFIRMADA (`0001`) e uma PENDENTE
(`0004`, callback 30–40 s ainda não vencido) — as duas ocupando vaga (R05) — e rodei os mesmos três
passos do item:

```
EX19=evt_wxnx7c
confirmada=tkt_wvucxd   status=confirmed
pendente=tkt_hwecxm     status=pending
--- ocupadas ---
 count
-------
     2
(1 row)

lotacao1_http=400
lotacao2_http=303
 lotacao
---------
       2
```

**Esperado x obtido (sentido):** `400` na lotação 1 (menor que as 2 ocupadas) e `303` na 2 — a recusa de
F1 usa a **contagem** que F4 deriva (`vagas_ocupadas`, R05): são duas porque a `pending` ocupa. Se quem
contasse fosse F1, a pendente não contaria e a lotação 1 passaria. Lotação final `2`. (ok) (R03, R05)

### Ressalva (sem correção)

O item X19 depende de um estado de `$E10` que o item anterior (X05) não deixa: o X05 cria `E10` com
lotação 5 e uma só compra confirmada, enquanto o X19 supõe lotação 3 + confirmada + pendente. Do jeito
que está, o X19 falha por causa do encadeamento, **não por defeito da feature** — o comportamento que
ele quer provar está correto (verificado acima). Fica registrado para quem for ajustar o contrato; não
alterei o contrato nem o produto (ADR 0004).

---

## Gates (pré-requisito 4 do contrato)

```
GATES_PROJETO=catraca-gates-avf4 GATES_WEB_PORT=8147 GATES_GATEWAY_PORTA=8148 GATES_DB_PORT=5444 ./scripts/gates.sh
==> Gates: lint (ruff)
All checks passed!
==> Gates: testes automatizados (pytest)
151 passed in 212.48s (0:03:32)
==> Gates: passou
```

Rodei os gates com um nome de projeto isolado (`catraca-gates-avf4`, portas 8147/8148/5444) para não
colidir com outros avaliadores rodando em paralelo na mesma máquina. Lint limpo e suíte completa
verde (**151 passed**). O `test_concorrencia.py` (F4-C4) e a suíte da feature
(`test_f4_vagas_e_compra.py`, **15 passed**) também rodaram contra o ambiente normal do worktree.

---

## Encerramento do ambiente

O ambiente foi derrubado ao fim com
`WEB_PORT=8114 GATEWAY_PORTA=8214 DB_PORT=5514 COMPOSE_PROJECT_NAME=catraca-av-f4 ./scripts/down.sh`
(nesse momento conferido: nenhum container do projeto `catraca-av-f4` restante). Nada foi commitado;
a única escrita no repositório foi este relatório.
