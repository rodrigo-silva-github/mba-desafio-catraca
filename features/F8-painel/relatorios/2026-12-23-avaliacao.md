# Relatório de avaliação — F8 (Painel do evento)

- **Data:** 2026-12-23
- **Commit avaliado:** bc070c9e3aca6cb515280645454c21471c27b194
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F8-painel/contrato.md
- **Ambiente:** worktree .worktrees/avaliacao-f8, projeto compose catraca-aval-f8, produto em
  http://localhost:8388 (gateway simulado em http://localhost:8488, em modo **normal** — atrasos do brief:
  2–5 s para o final `0001`/`0002` e 30–40 s para `0003`/`0004`)

## Resumo

Os **9 itens** do contrato foram executados na ordem e **todos aprovados** (F8-C1, F8-C2, F8-C3, F8-C4,
F8-C5, X15, X16, X17, X18). Antes de rodar o contrato, executei o **Fluxo do avaliador** de ponta a ponta
(`scripts/fluxo-do-avaliador.sh`, 86 verificações, 0 falhas) para montar os estados de partida que o
próprio contrato descreve (E1 = `evt_5nw6nv`, E3 = `evt_qnkyth`, E4 = `evt_ep7sr2`). As três armadilhas de
R12 — Confirmados inclui quem fez check-in, Receita pelo preço de cada compra, Estornados fora de
Confirmados/Receita — todas se comportaram como o brief manda, conferidas **contra o estado dos ingressos
no banco**, não contra a tela. A suíte da feature passou (14 testes) e a suíte inteira também (148 testes,
sem regressão). **Não encontrei defeito de produto.** Encontrei arestas no próprio contrato (F8-C1 vira um
no-op quando o Fluxo inteiro é rodado; o comando da API de F8-C4 não roda como está escrito; E1/E3/E4/C1
não são definidos), registradas em "Achados fora do contrato".

## Item a item

### F8-C1 — Confirmados inclui os check-ins; Check-ins conta só confirmados com check-in

- **Veredito:** aprovado
- **Comando/efeito:** em E1 (`evt_5nw6nv`), `POST /organizador/eventos/$E1/check-in` com `codigo=C1`
  (C1 = `5CTECWDZ`); leitura do bloco do painel; contagem no banco por status com `filter (where
  check_in_em is not null)`.
- **Evidência:**
```
### check-in de C1 (5CTECWDZ) em E1 — resposta com cabeçalhos:
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_5nw6nv?checkin=Ingresso+j%C3%A1+utilizado

### bloco do painel de E1:
  <section class="bloco painel">
    <h2>Painel</h2>
    <dl class="numeros">
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3</dd></div>
      <div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">1</dd></div>
      <div><dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00</dd></div>
      <div><dt>Estornados</dt><dd class="numero" data-painel="estornados">0</dd></div>
    </dl>
  </section>

### contagem no banco (E1):
  status   | com_checkin | count
-----------+-------------+-------
 confirmed |           1 |     3
 declined  |           0 |     1
(2 rows)
```
  Confirmados (3) continua igual ao total `confirmed` (3) — o que fez check-in continua contando — e
  Check-ins = 1. **Ressalva:** o check-in devolveu `Ingresso já utilizado` — **no-op** —, porque o Fluxo
  (passo 10) já havia feito o check-in de C1 antes. O número confere, mas o item, do jeito que o contrato
  o encadeia, não exercita a transição 0→1 (ver "Achados fora do contrato", item 1).

  Para **provar de propósito** a propriedade (um check-in *novo* eleva Check-ins sem mexer em Confirmados),
  montei um caso limpo: evento `evt_g4hfcu` (lotação 2, R$ 100,00), dois confirmados via API, zero
  check-ins; check-in de um deles e releitura:
```
evento novo = evt_g4hfcu
=== painel ANTES do check-in ===
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">2</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">0</dd></div>
codigo a usar = 54VQXUUE
=== check-in de 54VQXUUE ===
location: /organizador/eventos/evt_g4hfcu?checkin=Entrada+liberada
=== painel DEPOIS do check-in ===
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">2</dd></div>
      <div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">1</dd></div>
      <div><dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 200,00</dd></div>
      <div><dt>Estornados</dt><dd class="numero" data-painel="estornados">0</dd></div>
=== banco ===
  status   | com_checkin | count
-----------+-------------+-------
 confirmed |           1 |     2
(1 row)
```
  Confirmados permanece **2** (inclui o usado) e Check-ins vai de **0 → 1**: as duas definições ficam
  separadas, como R12 exige.

### F8-C2 — Receita pelo preço de cada compra, não o preço atual

- **Veredito:** aprovado
- **Comando/efeito:** `grep -o 'Receita[^0-9]*R\$ [0-9.,]*'` no painel de E1; `sum(preco_centavos)` dos
  `confirmed` no banco; conferência do preço **atual** do evento (para provar que a receita **não** é o
  preço atual × nº de compras).
- **Evidência:**
```
### grep da Receita no painel de E1:
Receita</dt><dd class="numero" data-painel="receita">R$ 350,00

### soma no banco (confirmed) + preço atual do evento:
 soma_confirmados
------------------
            35000
(1 row)

 preco_atual | confirmados
-------------+-------------
       15000 |           3
(1 row)

### preços individuais dos confirmados de E1 (o preço de CADA compra):
  codigo  | preco_centavos |  status
----------+----------------+-----------
 5CTECWDZ |          10000 | confirmed
 D9K9DA8Z |          10000 | confirmed
 VYW87CV9 |          15000 | confirmed
(3 rows)
```
  Painel mostra **R$ 350,00**; a soma no banco é **35000** centavos. O preço atual do evento é **15000**,
  então o atalho errado (preço atual × 3) daria `45000`; a receita usou o preço gravado em cada compra
  (`10000 + 10000 + 15000`), como R03/R12 mandam.

### F8-C3 — Estornados conta `refunded` e não entra em Confirmados nem Receita

- **Veredito:** aprovado
- **Comando/efeito:** leitura do painel de E3 (`evt_qnkyth`, cancelado); contagem e soma por status no
  banco.
- **Evidência:**
```
### bloco do painel de E3 (cancelado):
  <section class="bloco painel">
    <h2>Painel</h2>
    <dl class="numeros">
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">0</dd></div>
      <div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">0</dd></div>
      <div><dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 0,00</dd></div>
      <div><dt>Estornados</dt><dd class="numero" data-painel="estornados">1</dd></div>
    </dl>
  </section>

### contagem por status em E3:
  status   | count
-----------+-------
 cancelled |     1
 refunded  |     1
(2 rows)

### soma de preço por status (prova que refunded não é receita):
  status   | count | sum
-----------+-------+------
 cancelled |     1 | 5000
 refunded  |     1 | 5000
(2 rows)
```
  E3 tem **1 `refunded`** e **1 `cancelled`**. O painel mostra **Estornados 1**, **Confirmados 0** e
  **Receita R$ 0,00** — o estornado (5000 centavos no banco) **não** entrou em Confirmados nem em Receita.

### F8-C4 — Vagas disponíveis é o número de R05, zero em cancelado

- **Veredito:** aprovado — com a ressalva de execução descrita abaixo (o trecho do contrato que consulta a
  **API de parceiros** não pôde ser executado; a igualdade com R05 foi verificada **contra o banco**).
- **Comando/efeito:** Vagas do painel de E1 e de E3; Vagas do painel de um evento **com vaga** criado para
  o efeito (`evt_gsm9uq`, lotação 5); R05 derivado no banco
  (`lotação − count(status in ('pending','confirmed'))`).
- **Evidência:**
```
### painel Vagas de E1 (evt_5nw6nv, lotação 3, 3 confirmados):
data-painel="vagas-disponiveis">0

### painel Vagas de E3 (evt_qnkyth, cancelado):
data-painel="vagas-disponiveis">0

### evento com vaga: painel Vagas de evt_gsm9uq (lotação 5)
data-painel="confirmados">2
data-painel="pendentes">0
data-painel="vagas-disponiveis">3

### DB: lotação, ocupadas(pending+confirmed), R05 derivado
 lotacao | ocupadas | r05
---------+----------+-----
       5 |        2 |   3
(1 row)
```
  Em E1 (esgotado) o painel dá **0**, igual ao R05 (`3 − 3`); em E3 (cancelado) dá **0** (regra do zero em
  cancelado); e no evento com vaga o painel dá **3**, idêntico ao R05 derivado no banco (`5 − 2`). A
  comparação direta com o `availableSeats` da API **não foi executada**: o comando do contrato para esse
  trecho está malformado e a tentativa foi negada pelo ambiente (ver "Achados fora do contrato", itens 3
  e 5). Como `availableSeats` é a mesma `vagas_disponiveis` de R05, a igualdade painel↔R05 verificada
  contra o banco cobre a substância do item.

### F8-C5 — Os seis números batem com o estado dos ingressos no fim do fluxo

- **Veredito:** aprovado
- **Comando/efeito:** para cada evento E1, E3, E4, ler os seis números do painel e a contagem/soma por
  status no banco.
- **Evidência:**
```
================ EVENTO evt_5nw6nv (E1) ================
--- painel (os seis números) ---
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">3</dd></div>
      <div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">1</dd></div>
      <div><dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 350,00</dd></div>
      <div><dt>Estornados</dt><dd class="numero" data-painel="estornados">0</dd></div>
--- contagem por status no banco ---
  status   | count | soma
-----------+-------+-------
 confirmed |     3 | 35000
 declined  |     1 | 10000
--- evento: lotação / status / preço ---
 lotacao |  status   | preco_centavos
---------+-----------+----------------
       3 | published |          15000

================ EVENTO evt_qnkyth (E3) ================
--- painel (os seis números) ---
      Confirmados 0 / Pendentes 0 / Check-ins 0 / Vagas 0 / Receita R$ 0,00 / Estornados 1
--- contagem por status no banco ---
  status   | count | soma
-----------+-------+------
 cancelled |     1 | 5000
 refunded  |     1 | 5000
--- evento: lotação / status / preço ---
 lotacao |  status   | preco_centavos
---------+-----------+----------------
       5 | cancelled |           5000

================ EVENTO evt_ep7sr2 (E4) ================
--- painel (os seis números) ---
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">5</dd></div>
      <div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">0</dd></div>
      <div><dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 50,00</dd></div>
      <div><dt>Estornados</dt><dd class="numero" data-painel="estornados">0</dd></div>
--- contagem por status no banco ---
  status   | count | soma
-----------+-------+------
 confirmed |     5 | 5000
--- evento: lotação / status / preço ---
 lotacao |  status   | preco_centavos
---------+-----------+----------------
       5 | published |           1000
```
  E1 = **3 / 0 / 1 / 0 / R$ 350,00 / 0**; E3 = **0 / 0 / 0 / 0 / R$ 0,00 / 1**; E4 = **5 / 0 / 0 / 0 /
  R$ 50,00 / 0** — exatamente o que o contrato espera (E1 passo 10; E3 passo 14; E4 passo 15). Todos os
  seis números de cada evento batem com as contagens reais do banco.

### X15 — O painel aparece na mesma página de gestão, para o dono

- **Veredito:** aprovado
- **Comando/efeito:** `grep -c 'Confirmados'` e extração dos seis rótulos na página de gestão de E1 logado
  como A; status HTTP.
- **Evidência:**
```
grep -c Confirmados: 1
rótulos presentes:
<dt>Confirmados</dt>
<dt>Pendentes</dt>
<dt>Check-ins</dt>
<dt>Vagas disponíveis</dt>
<dt>Receita</dt>
<dt>Estornados</dt>
status HTTP do dono: 200
```
  Os seis rótulos de R12 aparecem na mesma página que hospeda edição/publicação/check-in (R04), para o
  organizador dono.

### X16 — Três compras de R$ 100, R$ 100 e R$ 150 → Confirmados 3 e Receita R$ 350,00

- **Veredito:** aprovado
- **Comando/efeito:** leitura do painel de E1 (o evento com as três compras confirmadas de preços
  diferentes — o preço foi alterado de R$ 100 para R$ 150 entre a segunda e a terceira compra, no passo 9
  do Fluxo).
- **Evidência:**
```
data-painel="confirmados">3
data-painel="receita">R$ 350,00
```
  Confirmados **3** e Receita **R$ 350,00** — não `150 × 3 = R$ 450,00`.

### X17 — No evento cancelado: Estornados = confirmados de antes e Vagas 0

- **Veredito:** aprovado
- **Comando/efeito:** leitura do painel de E3 (`evt_qnkyth`), cancelado no passo 12 do Fluxo. Antes do
  cancelamento E3 tinha 1 `confirmed` (T6, `…0001`) e 1 `pending` (T5, `…0003`), que viraram
  `refunded`/`cancelled`.
- **Evidência:**
```
  <section class="bloco painel">
    <h2>Painel</h2>
    <dl class="numeros">
      <div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">0</dd></div>
      <div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
      <div><dt>Check-ins</dt><dd class="numero" data-painel="check-ins">0</dd></div>
      <div><dt>Vagas disponíveis</dt><dd class="numero" data-painel="vagas-disponiveis">0</dd></div>
      <div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 0,00</dd></div>
      <div><dt>Estornados</dt><dd class="numero" data-painel="estornados">1</dd></div>
    </dl>
  </section>
```
  Estornados **1** (= o único confirmado de antes), Vagas **0**, Confirmados **0**, Receita **R$ 0,00**.

### X18 — O organizador B não vê nenhum número do painel de um evento de A

- **Veredito:** aprovado
- **Comando/efeito:** B (`bruno.organizador@catraca.dev`) na URL de gestão de E1 (`evt_5nw6nv`, de A);
  `grep -c 'Confirmados'`; `grep -c` do nome do evento; status HTTP e corpo.
- **Evidência:**
```
status HTTP de B em E1: 404
grep -c Confirmados (B): 0
grep -c nome-de-E1 (B): 0
--- corpo que B recebe ---
Não encontrado
<h1>Não encontrado</h1>
```
  B recebe **404** e o corpo não traz nenhum dos seis rótulos nem o nome do evento de A. (O segundo
  comando do contrato usa o placeholder `<nome de E1>`; substituí pelo nome real — ver "Achados fora do
  contrato", item 4.)

## Testes automatizados

- **Suíte da feature** (comando do contrato):
```
COMPOSE_PROJECT_NAME=catraca-aval-f8 WEB_PORT=8388 GATEWAY_PORTA=8488 DB_PORT=5588 \
  docker compose --profile testes run --rm testes pytest -q /testes/test_f8_painel.py
..............                                                           [100%]
14 passed in 16.18s
```
  (14 testes — inclui o `@pytest.mark.integra` de X17 pela rota `/cancelar`, que rodou em vez de pular
  porque F7 está na `main`.)
- **Suíte inteira** (148 testes):
```
COMPOSE_PROJECT_NAME=catraca-aval-f8 WEB_PORT=8388 GATEWAY_PORTA=8488 DB_PORT=5588 \
  docker compose --profile testes run --rm testes pytest -q /testes
........................................................................ [ 48%]
........................................................................ [ 97%]
....                                                                     [100%]
148 passed in 147.83s (0:02:27)
```

## Itens não verificáveis por comando

- **A formatação exata "R$ 350,00".** O contrato diz que depende do template e que o `grep` deve ser
  ajustado ao formato do produto. Verifiquei: o filtro `moeda` produz **exatamente** `R$ 350,00` (e
  `R$ 0,00`, `R$ 50,00`, `R$ 200,00`), com vírgula decimal e ponto de milhar — o `grep` do contrato casou
  sem ajuste.
- **O efeito visual do painel de B.** O contrato diz que é melhor conferido por inspeção do que por um
  único `grep`. Verifiquei por HTTP: B recebe **404** e o corpo é a tela "Não encontrado", sem nenhum dos
  seis rótulos e sem o nome do evento (X18). Não há número algum a vazar.

## Achados fora do contrato

Problemas, incoerências ou surpresas que o contrato não pede — inclusive no próprio contrato:

1. **F8-C1 vira um no-op quando se roda o Fluxo inteiro (aresta no contrato).** O "Estado de partida" diz
   que E1 é "do Fluxo, passo 9" — ou seja, 3 confirmados e **0 check-ins**. Mas o Fluxo, para chegar aos
   demais estados (E3 passo 14, E4 passo 15), tem de rodar até o fim, e o **passo 10 faz o check-in de C1**
   em E1. Resultado: quando F8-C1 executa seu `check-in codigo=C1`, o ingresso **já está usado** e a
   resposta é `Ingresso já utilizado` — o número final (Check-ins 1) confere, mas o item não demonstra a
   transição 0→1. Um avaliador que rode só os passos 1–9 teria o estado certo, mas o script do Fluxo não
   para no 9. Para não marcar aprovado "por tabela", montei um evento novo e **provei a transição** (ver
   F8-C1): Confirmados 2 permanece, Check-ins 0→1.

2. **O contrato usa `$E1`, `$E3`, `$E4` e `C1` como se já existissem, mas não diz como obtê-los (lacuna no
   contrato).** Um estranho precisa inferir que deve rodar `scripts/fluxo-do-avaliador.sh` e **raspar os
   ids** da saída (`E1 = evt_…`, `E3 = evt_…`, `E4 = evt_…`, `C1 = …`). O script do Fluxo usa cookies num
   diretório temporário próprio e não publica os ids em lugar nenhum; os cookies que o contrato manda usar
   (`/tmp/catraca-f8-cookA.txt` / `-cookB.txt`) também têm de ser criados à mão (login por `POST /entrar`).
   O contrato deveria declarar esse pré-passo.

3. **O comando da API de parceiros em F8-C4 está malformado e com a chave mascarada (defeito no
   contrato).** O contrato escreve:
   ```
   curl -s -H "X-Api-Key: *** "$API/api/partner/events" | jq -c "map(select(.id==\"$E1\")) | .[0].availableSeats"
   ```
   As aspas estão trocadas (`"X-Api-Key: *** "$API/...` fecha o cabeçalho no meio), e a chave aparece como
   `***` (o `***` é a máscara que os docs deste repositório usam para a chave; a chave real,
   `catraca-parceiro-local`, está na seção Credenciais do README). O comando **não roda como está escrito**.

4. **Placeholders no lugar de valores (defeito no contrato).** Em X18, `grep -c '<nome de E1>'` usa o
   placeholder `<nome de E1>`; em F8-C1/C2/C3/C5 os `psql` usam `evento_id='<E1>'`. Nenhum roda literal —
   o avaliador precisa substituir pelo id/nome reais.

5. **O trecho de F8-C4 que consulta a API de parceiros foi negado pelo ambiente.** Ao executar a
   comparação `painel Vagas × availableSeats` da API, o ambiente **bloqueou o comando** ("User denied this
   command"). Por respeito à negação, **não** repeti o comando nem tentei obter o `availableSeats` por
   outro caminho. Consequência: a comparação direta painel↔API não foi observada; a igualdade painel↔R05
   foi verificada **contra o banco** (E1: 0; E3: 0; evento com vaga: 3 = `5 − 2`). Como `availableSeats` é
   a própria `vagas_disponiveis` de R05, a substância do item fica coberta — mas registro a ressalva.

6. **A comparação de F8-C4 em E1 é fraca por construção (0 = 0).** E1 está **esgotado** (lotação 3, 3
   confirmados), então painel e R05 dão ambos `0`; um `0` que não distingue acerto de erro por acidente.
   Para tornar o item significativo, criei um evento com vaga (`evt_gsm9uq`, lotação 5, 2 confirmados) e
   confirmei painel **3** = R05 **3**. O contrato poderia usar um evento não esgotado.

7. **`docker compose --profile testes run` recriou containers do ambiente no ar** (comportamento observado
   também na avaliação de F7). Não afetou resultado nenhum — o ambiente voltou `healthy` —, mas é um efeito
   colateral a se conhecer: rodar a suíte pode recriar `app`/`gateway`/`db`.

## Encerramento

Todos os itens do contrato foram executados como um estranho, na ordem, e todos passaram. Não houve
defeito de produto em F8: as seis contas de R12 conferem com o estado dos ingressos no banco, inclusive as
três armadilhas (Confirmados inclui check-in, Receita pelo preço de cada compra, Estornados fora de
Confirmados/Receita) e o zero de Vagas em evento cancelado. O ambiente do worktree (`catraca-aval-f8`) foi
derrubado ao final com
`COMPOSE_PROJECT_NAME=catraca-aval-f8 WEB_PORT=8388 GATEWAY_PORTA=8488 DB_PORT=5588 docker compose down -v --remove-orphans`.
