# Relatório de avaliação — F6 (Check-in) — rodada 3

- **Data:** 2026-12-23
- **Commit avaliado:** `618c5461f9d7d528126ebc241c06d8a6d50d5bad` (confirmado com `git -C .worktrees/avaliacao-f6 rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F6-checkin/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f6`, projeto compose `catraca-av6`, produto em `http://localhost:8116`, gateway em `http://localhost:8216`, banco em `5516`, `GATEWAY_SPEED=normal`. Subida com `WEB_PORT=8116 GATEWAY_PORTA=8216 DB_PORT=5516 COMPOSE_PROJECT_NAME=catraca-av6 docker compose up -d --build --wait` (contrato usa `localhost:8000`; troquei só as portas).

## Resumo

Os **7 itens** do contrato (F6-C1..C4, X08, X09, X10) foram executados, na ordem, contra o ambiente de verdade. **7 aprovados, 0 reprovados.** Nenhum defeito de produto apareceu.

Estado de partida montado pelo **caminho manual** do próprio contrato (a seed cria só os usuários): E1=`evt_h56kj2` (publicado) com C1=`AFTZYKJG` (`confirmed`, vitrine, cartão …0001) e C2=`9V9FD8WM` (`pending`, API, cartão …0004), `ticketId` T1=`tkt_xhmbx9`; E3=`evt_hzmpmv` (cancelado) com C6=`DG3U8CFF`; E2=`evt_wkj99v` (outro evento) com C3=`DPFHYZ2Y` para o X09. Os itens compartilham C1 e cada um começou do estado de partida (`check_in_em = null` restaurado antes dos itens que consomem C1).

**Testes automatizados (rodados por mim, neste commit):** `test_f6_checkin.py` → **17 passed**; `test_concorrencia_edicao_e_cancelamento.py` → **2 passed** (a corrida do F6-C3, em verde).

**Contexto honesto:** os gates do projeto (lint + suíte completa) foram rodados pelo **coordenador**, neste mesmo commit — lint limpo, 151 testes passaram. Não são evidência minha; registro como contexto. Eu não rodei `./scripts/gates.sh` (oito avaliadores ao mesmo tempo derrubariam a máquina).

Observação: o contrato atual **já incorpora** as correções apontadas na avaliação anterior (`-d` sem `-X POST` nos comandos de check-in; `psql` com `'$C1'`/`'$C2'` em vez de nomes literais; aviso explícito de que a seed não cria o estado de partida). Todos os comandos rodaram como escritos, sem improviso.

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
```
As **cinco** mensagens de R10 saíram na ordem pedida. (Em E3 o texto `Evento cancelado` aparece 4× no HTML — cabeçalho do painel, aviso, etc.; presente no lugar do campo.) O `pending` C2 ainda estava `pending` no momento do teste:
```
  codigo  | status  | check_in_em
----------+---------+-------------
 9V9FD8WM | pending |
```

---

### F6-C2 — Check-in de um `confirmed` grava `checkedIn` e o painel conta Check-ins 1

- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C1 (`confirmed`); consultar o ingresso pela API e o painel.
- **Evidência (saída crua):**
```
== reset check-in de C1 ==
UPDATE 1
== F6-C2.1 submete C1 (resposta apos redirect) ==
Check-ins
Entrada liberada
== F6-C2.2 API checkedIn ==
true
== F6-C2.3 banco ==
  codigo  |  status   |         check_in_em
----------+-----------+------------------------------
 AFTZYKJG | confirmed | 2026-12-23 23:44:05.34448+00
(1 row)
== F6-C2.4 painel de E1 ==
Confirmados
confirmados">1
Check-ins
check-ins">1
confirmados viram estornados e os
```
`checkedIn` = `true`; `check_in_em` deixa de ser NULL; `status` continua `confirmed`; o painel mostra **Check-ins 1** e **Confirmados 1** (inalterado). Atende.

---

### F6-C3 — O mesmo código não libera duas vezes

- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C1 duas vezes seguidas (do estado de partida: C1 `confirmed`, sem check-in); mais a corrida contra o cancelamento.
- **Evidência — as duas mensagens e o painel (saída crua):**
```
== reset check-in de C1 ==
UPDATE 1
== F6-C3.1 primeira ==
Entrada liberada
== F6-C3.2 segunda ==
Ingresso já utilizado
== F6-C3.3 painel apos segunda ==
Check-ins
check-ins">1
== F6-C3.4 banco (timestamp nao reescrito) ==
  codigo  |  status   |          check_in_em
----------+-----------+-------------------------------
 AFTZYKJG | confirmed | 2026-12-23 23:44:11.754118+00
(1 row)
```
A primeira libera, a segunda diz `Ingresso já utilizado` e o painel **continua** Check-ins 1 (o timestamp não é reescrito).
- **Evidência — a corrida (o encontro com F7), teste do repositório em verde:**
```
cd .worktrees/avaliacao-f6 && docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 6.18s
```
O teste `test_r11_check_in_concorrente_nao_usa_ingresso_estornado` cancela o evento entre a leitura do ingresso e a gravação do check-in, e exige que o produto **não** marque como usado o ingresso que virou `refunded` e que a resposta seja `Evento cancelado` (não `Entrada liberada`) — passou. Atende.

---

### F6-C4 — `pending` responde "Ingresso não confirmado" e não é marcado

- **Veredito:** **aprovado**
- **Comando/efeito:** submeter C2 (`pending`, comprado pela API com o cartão …0004) **dentro da janela** de 30–40 s; conferir o banco.
- **Evidência (saída crua):**
```
== F6-C4 mensagem ==
Ingresso não confirmado
== F6-C4 banco ==
 status  | check_in_em
---------+-------------
 pending |
(1 row)
```
Mensagem `Ingresso não confirmado`; `check_in_em` continua NULL e o `status` **não** vira `confirmed` (segue `pending`). Atende — o check-in foi feito com o ingresso ainda `pending`, exatamente como o item pede.

---

### X08 — Formulário de check-in na página de gestão; cancelado mostra "Evento cancelado"

- **Veredito:** **aprovado**
- **Comando/efeito:** abrir a página de gestão (URL própria de R04) de um evento publicado (E1) e de um cancelado (E3).
- **Evidência (saída crua):**
```
== X08: pagina de E1 (publicado) - campo de check-in ==
>Check-in<
<form method="post" action="/organizador/eventos/evt_h56kj2/check-in" class="formulario-linha">
name="codigo"
== X08: pagina de E3 (cancelado) - Evento cancelado no lugar do campo ==
      4 Evento cancelado
```
O evento publicado tem o **campo de check-in** (`<form ... action=".../check-in">` com `name="codigo"`). O cancelado mostra `Evento cancelado` (4 ocorrências) e o campo `name="codigo"` **não** aparece. Atende.

---

### X09 — O código de "Meus ingressos" é o aceito; não cruza eventos

- **Veredito:** **aprovado**
- **Comando/efeito:** usar o código exibido em "Meus ingressos" (compra de E1 na vitrine) no check-in de E1 (aceita); usar o código de um ingresso de **outro** evento (C3, de E2) no check-in de E1.
- **Evidência (saída crua):**
```
== reset check-in de C1 ==
UPDATE 1
== X09: codigo exibido em Meus ingressos (participante) ==
class="codigo">6PGWDF57
class="codigo">AFTZYKJG
== X09: check-in de E1 com o codigo de E1 (C1) ==
Entrada liberada
== X09: check-in de E1 com o codigo de OUTRO evento (C3, de E2) ==
Ingresso inválido para este evento
== C3 pertence a E2? ==
  codigo  | evento_id  |         nome
----------+------------+-----------------------
 AFTZYKJG | evt_h56kj2 | E1 - Jazz no Porão
 DPFHYZ2Y | evt_wkj99v | E2 - Roda de Conversa
```
O código `AFTZYKJG` (que é o exibido em "Meus ingressos" para E1) foi aceito; o código `DPFHYZ2Y`, de E2 (`evt_wkj99v`), cai no ramo 1 (`Ingresso inválido para este evento`) e não cruza. O lookup por `(evento_id, codigo)` está correto. Atende.

> Nota: `6PGWDF57` também apareceu em "Meus ingressos"; é um ingresso de `evt_j7xhtq` ("Vitrine ae74ba") criado pela **suíte de testes** que rodei antes deste item — dado de teste, não afeta o veredito.

---

### X10 — O organizador B não faz check-in no evento de A

- **Veredito:** **aprovado**
- **Comando/efeito (como no contrato):**
```
curl -s -b /tmp/catraca-f6-cookB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d "codigo=$C1" -w '\n%{http_code}\n'
```
- **Evidência (saída crua, recortada para os trechos relevantes):**
```
== reset check-in de C1 ==
UPDATE 1
== X10: B tenta check-in no evento de A (status + body) ==
<!doctype html>
...
  <h1>Não encontrado</h1>
  <p>Evento não encontrado.</p>
...
HTTP_STATUS=404
== X10: C1 foi marcado? (deve continuar NULL) ==
  codigo  |  status   | check_in_em
----------+-----------+-------------
 AFTZYKJG | confirmed |
(1 row)
```
B recebe **404** (`Evento não encontrado.`) — o evento de A nem é revelado a B; a mensagem `Entrada liberada` **não** aparece e o `checkedIn` de C1 **não** muda (segue NULL). Atende.

---

## Itens não executáveis por comando

Nenhum. Todos os 7 itens foram executados com comando e produziram evidência crua.

## Notas sobre o contrato (não são defeito de produto)

1. **Os comandos de check-in agora funcionam como escritos.** O contrato atual usa `curl -sL -d ...` **sem** `-X POST` (com o aviso explícito de que `-d` já implica POST e que `-X POST` combinado com `-L` viraria 405 no alvo do redirect 303). Rodei exatamente assim e as mensagens apareceram. A falha apontada na rodada anterior **está corrigida** no contrato.
2. **Os `psql` usam `'$C1'`/`'$C2'`** (a variável), não os nomes literais — as consultas devolveram as linhas esperadas.
3. **O "estado de partida" não vem da seed.** A seed cria só os usuários; segui o **caminho manual** do próprio contrato para criar E1/E2/E3 e os ingressos. O contrato agora declara isso explicitamente. Sem montar esse estado, um ambiente recém-subido não tem E1.
4. **E3 cancelado é producível nesta `main`:** a rota `POST /organizador/eventos/{id}/cancelar` (F7) respondeu `303` e cancelou E3 — não foi preciso forçar `status` no banco.

## Testes automatizados (evidência adicional, rodados por mim)

```
# test_concorrencia_edicao_e_cancelamento.py (a corrida do F6-C3)
..                                                                       [100%]
2 passed in 6.18s

# test_f6_checkin.py
.................                                                        [100%]
17 passed in 8.42s
```

Contra o ambiente de verdade (sem mock), `GATEWAY_SPEED=normal`.

## Contexto (NÃO é evidência minha)

Os gates do projeto (lint + suíte completa) foram rodados pelo **coordenador**, neste mesmo commit `618c5461`: lint limpo e 151 testes passaram. Registro como contexto; a suíte inteira de F6 eu não rodei (evitando a carga simultânea de oito avaliadores).
