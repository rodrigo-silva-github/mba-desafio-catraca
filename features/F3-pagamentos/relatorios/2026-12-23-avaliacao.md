# Relatório de avaliação — F3 (Pagamentos: gateway simulado e resposta assíncrona)

- **Data:** 2026-12-23
- **Commit avaliado:** 354bbafc0e75e0d86d04cce6e21ee3adeabb052b
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F3-pagamentos/contrato.md
- **Ambiente:** worktree .worktrees/avaliacao-f3, projeto compose catraca-aval-f3, produto em http://localhost:8333

## Resumo

Os **11 itens verificáveis** do contrato (F3-C1 a F3-C8, X04, X05, X13) foram executados, na ordem,
contra o produto real no modo padrão (`GATEWAY_SPEED=normal`): **11 aprovados, 0 reprovados**. A suíte
automatizada da feature passou (**14/14**) e a suíte inteira também (**148/148**). O produto cumpre o
que a feature promete: o gateway decide pelo final do cartão, a compra responde `202` sem esperar o
gateway, o callback é idempotente e uma resposta tardia não ressuscita ingresso de evento cancelado.

Os dois problemas que encontrei são **defeitos do contrato**, não do produto: (1) o contrato fixa os
arquivos de cookie em `/tmp/orgA.txt` e `/tmp/part.txt`, que **colidem com os avaliadores irmãos**
(aval-f1, aval-f4) rodando em paralelo no mesmo `/tmp` — sem perceber, a sessão troca no meio da
execução e os itens falham de forma fantasma; (2) a sonda de 36 s do item F3-C2 cai **dentro** da
janela aleatória de 30–40 s do brief, então às vezes lê `pending` onde a regra permite `confirmed`.

## Pré-requisitos de ambiente (conferidos)

- Subida: `./scripts/up.sh` → produto, banco e gateway de pé, seed carregada.
- Gateway no modo padrão:
```
$ curl -s "$GW/saude"
{"status":"ok","modo":"normal"}
```
- Login do organizador A e do participante OK (a lista de eventos do organizador responde `200`).

> Nota de execução: por causa da colisão de cookie descrita em **Achados fora do contrato**, os itens
> foram executados com os arquivos de cookie em caminhos únicos deste avaliador (`/tmp/f3_orgA.txt`,
> `/tmp/f3_part.txt`). Fora isso, os comandos são os do contrato, como escritos.

## Item a item

### F3-C1 — O gateway decide pelo final do cartão
- **Veredito:** aprovado
- **Comando/efeito:** `novo_evento` + 5 `compra_api` (0001, 0002, 0009, 0003, 0004); `sleep 6`; depois
  dos lentos, `sleep 41`.
- **Evidência:**
```
evento=evt_hedke4
tkt_4j3zk6 -> confirmed      # final 0001
tkt_9ybtd8 -> declined       # final 0002
tkt_9veavh -> declined       # final 0009 (outro)
lentos iniciados em 21:49:20
tkt_bf7cvn -> confirmed      # final 0003
tkt_xdznfw -> declined       # final 0004
```
Os cinco veredictos batem com a tabela do brief.

### F3-C2 — O atraso padrão segue a tabela do brief
- **Veredito:** aprovado
- **Comando/efeito:** `0001` lido em 2 s e 6 s; `0003` lido em 6 s e 36 s.
- **Evidência:**
```
evento=evt_kazxfb
2s: pending
6s: confirmed
6s(lento): pending
36s(lento): confirmed
modo={"status":"ok","modo":"normal"}
```
`0001` pendente em 2 s e confirmado em ~6 s (faixa 2–5 s + callback); `0003` pendente em 6 s e
confirmado em 36 s (faixa 30–40 s). **Ressalva:** a leitura de 36 s é frágil — ver o defeito de
contrato nº 2 em *Achados*. Numa execução anterior, a mesma compra ainda estava `pending` em 36 s
porque o gateway sorteou `atraso_ms=39635`:
```
cob_nv4bwnx7 final=0003 atraso_ms=39635 resultado=approved entregue=true
```
E ela confirmou depois, dentro da janela (`resposta_do_gateway_em = 21:48:35.69`). Ou seja, o produto
está correto; a sonda do contrato é que é apertada.

### F3-C3 — A compra é respondida sem esperar o gateway
- **Veredito:** aprovado
- **Comando/efeito:** `time curl ... purchases` com o cartão lento `0003`.
- **Evidência:**
```
evento=evt_gty3pv
202
real    0m0.017s
user    0m0.000s
sys     0m0.032s
status na resposta: pending
 status
---------
 pending
(1 row)
```
`202` em 17 ms contra um cartão que decide em 30–40 s; a resposta é `pending` e o ingresso no banco
também. (R06)

### F3-C4 — Aprovado vira `confirmed`; recusado vira `declined` e libera a vaga
- **Veredito:** aprovado
- **Comando/efeito:** evento com lotação 1; compra `0002` (recusa) e depois `0001` (aprova).
- **Evidência:**
```
evento=evt_xrn44t
0002 -> declined
 count
-------
     0
(1 row)
0001 -> confirmed
```
A recusa libera a vaga (contagem de `pending`+`confirmed` volta a `0`) e a aprovação confirma. (R08)

### F3-C5 — O callback é idempotente
- **Veredito:** aprovado
- **Comando/efeito:** aplica `approved` de novo e depois o contrário (`declined`).
- **Evidência:**
```
evento=evt_6zgaq2
antes: confirmed
REF=cob_fg6b9ht3
callback http: 200
depois: confirmed
  status
---------
 confirmed
(1 row)
--- tentando o resultado CONTRARIO (declined) ---
callback http: {"resultado":"ignorado_status"} body=200
depois do contrario: confirmed
```
A segunda aplicação (mesmo com resultado contrário) é no-op: HTTP `200`, corpo `ignorado_status`,
status inalterado. (R08)

### F3-C6 — Resposta tardia após cancelamento não muda o status
- **Veredito:** aprovado
- **Comando/efeito:** compra `0003` (aprova, mas lento); cancelamento do evento em seguida; `sleep 45`.
- **Evidência:**
```
evento=evt_pywcgt ticket=tkt_8v88ct compra em 21:51:35
cancelar http=303
F3-C6 status: cancelled   (em 21:52:20)
```
45 s depois, quando o gateway já teria aprovado, o ingresso continua `cancelled`. (R11; F7 na main)

### F3-C7 — O modo padrão roda sem nenhuma chave real
- **Veredito:** aprovado
- **Comando/efeito:** o `grep` de provedores reais e um `./scripts/up.sh` extra.
- **Evidência:**
```
$ grep -RIn -Ei 'stripe|mercadopago|pagarme|api[_-]?key.*pag|secret.*pay' app gateway compose.yaml .env.example
nenhuma chave de pagamento
$ ./scripts/up.sh >/dev/null 2>&1 && echo 'subiu no modo simulado'
subiu no modo simulado
```
Nenhuma referência a provedor real; a única chave é a de parceiro; o produto sobe e opera no modo
simulado. (harness)

### F3-C8 — Cartão fora do formato de 16 dígitos é rejeitado antes de criar ingresso
- **Veredito:** aprovado
- **Comando/efeito:** API com `cardNumber:"123"`; vitrine com `cartao=123`; contagem de ingressos.
- **Evidência:**
```
evento=evt_acd5xc
--- API cartao 123 ---
{"error":"invalid_request"}
422
--- vitrine cartao 123 ---
400
 count
-------
     0
(1 row)
```
API `422 invalid_request`, vitrine `400` e nenhum ingresso criado. (brief)

### X04 — E04 F4→F3 (o gateway recebe a solicitação logo após a compra)
- **Veredito:** aprovado
- **Comando/efeito:** compra `0003` (lento) e leitura imediata da linha do banco.
- **Evidência:**
```
evento=evt_pf3usw
 status  | referencia_pagamento
---------+----------------------
 pending | cob_8cu8wnrv
(1 row)
```
Imediatamente após a compra o ingresso está `pending` e `referencia_pagamento` já existe (o produto
acionou o gateway). (R06)

### X05 — E05 F3→F4 (aprovado sai de `pending` para `confirmed` em até 5 s)
- **Veredito:** aprovado
- **Comando/efeito:** compra `0001`; `sleep 5`; status e contagem de confirmados.
- **Evidência:**
```
evento=evt_5sh77n
status: confirmed
 count
-------
     1
(1 row)
```
Em 5 s o ingresso está `confirmed` e a contagem de confirmados do evento é `1`. (R08, R12)

### X13 — E13 F3→F7 (resposta tardia de `0004` não tira o `cancelled`)
- **Veredito:** aprovado
- **Comando/efeito:** compra `0004` (recusa, mas lenta); cancelamento do evento; `sleep 45`.
- **Evidência:**
```
evento=evt_cv3umf ticket=tkt_nrr2hx compra em 21:52:20
cancelar http=303
X13 status: cancelled   (em 21:53:05)
```
45 s depois (quando o gateway responde "recusado"), o ingresso continua `cancelled`. (R11)

## Testes automatizados (evidência adicional)

- Feature:
```
$ docker compose --profile testes run --rm testes pytest -q /testes/test_f3_pagamentos.py
14 passed in 51.70s
```
- Suíte inteira:
```
$ docker compose --profile testes run --rm testes pytest -q /testes
148 passed in 141.42s (0:02:21)
```
Observação: rodada direta contra o ambiente no ar, o gateway estava em `GATEWAY_SPEED=normal` (o
`testes` do compose não força `rapido`; quem força é o `scripts/gates.sh`). Os testes da F3 são
agnósticos ao modo — leem o `modo` em `GET /saude` e comparam com a faixa vigente — então passaram
mesmo no modo padrão.

## Itens não verificáveis por comando

- **"Nada de PAN persistido"** (decisão 9): conferido por inspeção do banco. `\d ingressos` não tem
  coluna de número de cartão — só `final_cartao text` — e os valores guardados são os 4 dígitos:
  ```
  $ psql -c "\d ingressos" | grep -iE 'cartao|pan|numero|card'
   final_cartao           | text                     |
  $ psql -c "select id, final_cartao, referencia_pagamento from ingressos order by criado_em desc limit 3;"
       id     | final_cartao | referencia_pagamento
  ------------+--------------+----------------------
   tkt_nrr2hx | 0004         | cob_95ekgsyb
   tkt_8v88ct | 0003         | cob_79zxfrrk
   tkt_4rk4hm | 0001         | cob_prq5qa6n
  ```
- **"O resultado do gateway é agendado, não um `sleep` interno"**: conferido por inspeção do código do
  serviço. `gateway/gateway/main.py` responde `202` na hora e dispara a entrega em segundo plano
  (`asyncio.create_task(_decidir_depois(cobranca))`), dormindo o atraso **fora** do caminho de resposta.
  A decisão vem de `gateway/gateway/regras.py` (`TABELA` final→resultado/faixa). Confirmado na prática:
  o `202` do F3-C3 saiu em 17 ms para um cartão de 30–40 s.
- **"A referência é gerada pelo produto"**: conferido pelo formato `cob_…` na coluna
  `referencia_pagamento` (ex.: `cob_8cu8wnrv`, `cob_fg6b9ht3`), gravada por F4 antes de acionar o
  gateway, como a spec decide.

## Achados fora do contrato

1. **Defeito no contrato — os arquivos de cookie em `/tmp` colidem entre avaliadores paralelos.**
   O passo 2 dos pré-requisitos grava as sessões em `/tmp/orgA.txt` e `/tmp/part.txt`, e os helpers
   (`novo_evento`, etc.) leem desses caminhos fixos. Como a onda roda com vários avaliadores no mesmo
   host, os irmãos `catraca-aval-f1` e `catraca-aval-f4` (visíveis em `docker ps`) escrevem **nos
   mesmos arquivos**, com tokens válidos nos bancos deles e não no meu. Sintoma: um item funciona e o
   seguinte falha com a sessão "sumida" — `novo_evento` devolve vazio, o `GET /organizador/eventos`
   responde `303 → /entrar?erro=Entre+para+continuar`, e o token no arquivo de cookie não existe em
   `sessoes`:
   ```
   $ awk '/catraca_sessao/{print $7}' /tmp/orgA.txt
   JEv_SvLNMvL_ALpna-u0ZupN8M4ZPcNO6sX4n2J3CEc
   $ psql -c "select token from sessoes where token='JEv_SvLNMvL_ALpna-u0ZupN8M4ZPcNO6sX4n2J3CEc';"
    token | usuario_id
   -------+------------
   (0 rows)
   ```
   Isto **não é defeito do produto** (sessões ficam no banco com validade de 7 dias e um login novo
   persiste normalmente), mas **quebra o contrato**: rodar os comandos "como estão escritos" produz
   falhas fantasma. Correção sugerida: caminhos de cookie por ambiente (p.ex. `$COMPOSE_PROJECT_NAME`
   no nome do arquivo), como fiz para concluir a avaliação.

2. **Defeito no contrato — a sonda de 36 s do F3-C2 cai dentro da janela aleatória de 30–40 s.**
   O comando lê o `0003` uma única vez em `36 s`, mas a tabela do brief manda o gateway responder
   **entre 30 e 40 s**, sorteando o atraso (`random.uniform(30,40)`). Sempre que o sorteio cai em
   `>36 s`, a leitura mostra `pending` onde o item espera `confirmed` — foi o que vi na primeira
   execução (`atraso_ms=39635`). O item F3-C1, mais cuidadoso, usa `sleep 41`. Correção sugerida: subir
   a sonda do F3-C2 para 41 s (ou ler em laço até 40 s).

3. **Menor — a docstring do teste afirma `GATEWAY_SPEED=rapido`, mas a suíte direta roda em `normal`.**
   `tests/test_f3_pagamentos.py` diz "a suíte roda com `GATEWAY_SPEED=rapido`", porém o serviço `testes`
   do `compose.yaml` não define `GATEWAY_SPEED` e o gateway sobe no modo padrão; só o `scripts/gates.sh`
   força `rapido`. Não afeta o resultado (os testes leem o modo em `/saude` e se adaptam, e passaram em
   `normal`), mas a afirmação só vale sob os gates.

4. **Transitório, não reproduzido — perda de sessão numa primeira execução.** Antes de identificar a
   colisão do item 1, observei uma sessão válida deixar de valer entre dois itens. Depois de isolar os
   cookies, o mesmo login persistiu sem problema por toda a bateria (inclusive nos ~45 s de espera).
   Trato como efeito do item 1, não como defeito do produto.

### Observações de conformidade (sem defeito)

- Vocabulário de status respeitado (`pending`/`confirmed`/`declined`/`cancelled`/`refunded`); nada de
  string solta nos retornos observados.
- Nenhuma chamada ao gateway aparece dentro da resposta HTTP da compra (o `202` sai em milissegundos e
  a cobrança é enviada em thread de fundo), como exige o ADR 0003.
- O modo padrão do avaliador é `normal`; a única chave no ambiente é `PARTNER_API_KEY`.
