# Avaliação F1 — Eventos (rodada 5)

- **Data:** 2026-12-24 01:50 UTC (`date -u`)
- **Commit avaliado:** `bc057903f5b412bf7e0e60e8fda5616afb374821` (`git rev-parse HEAD`, worktree `.worktrees/avaliacao-f1-r5`, branch `avaliacao/f1-rodada-5`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash

Esta é a **rodada 5** do F1, sobre o contrato com **X19 e X20 reescritos** (commit `bc05790`, PR #26
`fix/f1-x19-x20`) para criarem, publicarem e usarem o **próprio evento**, em vez do `$E1` que o X11 já
cancelou no ponto em que eles rodam. A **rodada 4**, do commit `47139be`, está no diretório
(`2026-12-24-avaliacao-rodada-4.md`) e **não foi editada** — foi ela que apontou o defeito de ordenação
que esta correção do contrato resolve.

## Como esta rodada foi executada

Contrato vigente lido inteiro, incluindo o **Estado de partida**, e executado **como um estranho**, item a
item, na ordem do documento, do F1-C1 em diante. O `$E1` **não** foi criado à mão: nasceu no F1-C1 e foi
publicado no F1-C4. Só o `$DRAFT` e o `$DRAFT_CANCEL` foram criados no Estado de partida, com o corte da
query no `?` do `Location` (o mesmo corte usado em todo item que cria evento e reusa o id). Os dois itens
novos — **X19 e X20** — foram rodados **ao pé da letra**, com o próprio evento que cada um cria e publica,
sem nenhuma adaptação.

**Portas (substituindo `$WEB`/`$API`/`$GW` do contrato):** produto em `http://localhost:8119`; API de
parceiros **no próprio produto**, sob `/api/partner` (então `$WEB = $API = http://localhost:8119`);
gateway de pagamento simulado em `http://localhost:8219`. Projeto de compose `catraca-av-f1r5`, subido com
`WEB_PORT=8119 GATEWAY_PORTA=8219 DB_PORT=5519 COMPOSE_PROJECT_NAME=catraca-av-f1r5 ./scripts/up.sh`.

**Segredos/visores:** os comandos usam a variável `$KEY` (`catraca-parceiro-local`) no cabeçalho `X-Api-Key`.
Algumas ferramentas desta máquina mascaram o valor desse cabeçalho como `***` — ruído do visor, não do
repositório; não foi contado como defeito.

**Gates:** os `./scripts/gates.sh` do projeto são do coordenador e **não** foram rodados nesta avaliação
(mesma decisão das rodadas 3 e 4). Aqui rodaram-se os testes da própria feature: `test_f1_eventos.py` e
`test_concorrencia_edicao_e_cancelamento.py`.

**Ruído de ambiente (não é defeito do produto):** o `$WEB` do terminal foi reescrito por outra origem para
`http://localhost:8120` no meio da avaliação; por isso as variáveis foram fixadas **inline** em cada bloco
de comando (produto em `:8119`). Nenhum comando do contrato foi alterado por causa disso.

## Estado de partida

```
psql: select count(*) from eventos;  →  0        (a seed cria só usuários)
psql: select count(*) from usuarios; →  3
login orgA                            →  303
DRAFT=evt_vd88mz  DRAFT_CANCEL=evt_d6ygu7        (ambos draft, lotação 5)
```

---

## F1-C1 — Criar evento grava `draft` e não aparece na vitrine nem na API

**Veredito: APROVADO**

```
POST /organizador/eventos (Jazz no Porão, 2027-01-15T21:00, Porão, lotação 2, R$ 100,00)  →  HTTP 303
E1=evt_kf76ar

psql: select status,lotacao,preco_centavos from eventos where nome='Jazz no Porão';
 status | lotacao | preco_centavos
--------+---------+----------------
 draft  |       2 |          10000

curl "$WEB/" | grep -c 'Jazz no Porão'                            →  0
curl -H "X-Api-Key: *** " $API/api/partner/events \
  | jq 'map(select(.name=="Jazz no Porão"))|length'              →  0
```

Esperado: `303`; `draft|2|10000`; vitrine `0`; API `0`. Confere em todos os quatro.

## F1-C2 — Data de início no passado é rejeitada, na criação e na edição

**Veredito: APROVADO**

```
POST /organizador/eventos (Passado, inicio=2020-01-01T20:00)     →  HTTP 400
psql: select count(*) from eventos where nome='Passado';         →  0
POST /organizador/eventos/$E1/editar (inicio=2020-01-01T20:00)   →  HTTP 400
psql: select inicio from eventos where id='$E1';
         inicio
------------------------
 2027-01-16 00:00:00+00     (antes e depois da edição: inalterado)
```

Esperado: criação `400` e nada gravado (`0`); edição `400` e `inicio` de E1 inalterado. `2027-01-16 00:00:00+00`
é o mesmo instante que `2027-01-15T21:00` do formulário (fuso `America/Sao_Paulo`, UTC−3) — não mudou.

## F1-C3 — Lotação 0 ou preço 0 é rejeitado

**Veredito: APROVADO**

```
POST /organizador/eventos (SemVaga, lotacao=0, preco=10.00)      →  HTTP 400
POST /organizador/eventos (DeGraca, lotacao=5, preco=0)          →  HTTP 400
psql: select count(*) from eventos where nome in ('SemVaga','DeGraca');   →  0
```

Esperado: ambos `400`; contagem `0`. Confere.

## F1-C4 — Publicar torna `published` e o evento passa a aparecer na vitrine e na API

**Veredito: APROVADO**

```
POST /organizador/eventos/$E1/publicar                           →  HTTP 303
psql: select status from eventos where id='$E1';                 →  published
curl "$WEB/" | grep -c 'Jazz no Porão'                           →  1
curl -H "X-Api-Key: *** " $API/api/partner/events \
  | jq '.[]|select(.name=="Jazz no Porão")|.id'                  →  "evt_kf76ar"
```

Esperado: `303`; `published`; vitrine ≥ `1`; a API devolve o id. Confere.

## F1-C5 — Reduzir a lotação abaixo das vagas ocupadas é rejeitado; aumentar é aceito

**Veredito: APROVADO**

Cenário: `$E1` publicado, lotação 2. Duas compras **pela API** (o contrato admite "vitrine ou API"), cartão
de final `0001` (aprovado pelo gateway) → ocupam as 2 vagas.

```
compra 1 (API, cartao=4000000000000001)  →  HTTP 202
compra 2 (API, cartao=4000000000000001)  →  HTTP 202
psql: select status,count(*) from ingressos where evento_id='$E1' group by status;
  status  | count
----------+-------
 pending  |     2        (a pending ocupa vaga, R05)

POST /organizador/eventos/$E1/editar (lotacao=1)   →  HTTP 400
psql: select lotacao from eventos where id='$E1';  →  2      (segue 2)
POST /organizador/eventos/$E1/editar (lotacao=3)   →  HTTP 303
psql: select lotacao from eventos where id='$E1';  →  3
```

Esperado (sequencial): reduzir para 1 → `400` e lotação segue `2`; aumentar para 3 → `303` e lotação vira `3`.
Confere.

**Corrida (o encontro com F4):** teste da corrida em verde.

```
$ docker compose --profile testes run --rm testes \
    pytest -q /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 7.03s
```

## F1-C6 — Mudar o preço não altera compras anteriores; novas compras usam o preço novo

**Veredito: APROVADO**

```
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em;
 →  10000, 10000                       (compras anteriores, preço antigo)

POST /organizador/eventos/$E1/editar (preco=150.00)         →  HTTP 303
POST /api/partner/events/$E1/purchases (nova compra, 0001)  →  HTTP 202
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em;
 →  10000, 10000, 15000                (a nova grava 15000)
```

Esperado: ingressos anteriores seguem `10000`; o comprado depois grava `15000`. Confere.

## F1-C7 — Cada evento tem URL própria de gestão, que hospeda todas as ações

**Veredito: APROVADO**

```
GET /organizador/eventos/$E1   (E1 PUBLISHED)   →  HTTP 200
blocos na página de E1:
  /organizador/eventos/evt_kf76ar/check-in
  /organizador/eventos/evt_kf76ar/cancelar
  /organizador/eventos/evt_kf76ar/editar

# mesma URL própria, agora em rascunho (DR criado pelo próprio item):
DR=evt_kpwsak
blocos na página de DR (draft):
  /organizador/eventos/evt_kpwsak/check-in
  /organizador/eventos/evt_kpwsak/editar
  /organizador/eventos/evt_kpwsak/publicar      ← o bloco "publicar" só existe em rascunho
```

Esperado: `200`; o HTML traz editar/cancelar/check-in (e o painel, com F8); no `draft`, a **mesma** URL traz
o bloco `publicar`. Confere: o "publicar" aparece apenas no rascunho e é servido pela própria URL do evento
(`/organizador/eventos/{id}/publicar`).

## X01 — E01 F2→F1 (sessão do organizador na página de gestão)

**Veredito: APROVADO**

```
logado:    curl -b orgA "$WEB/organizador/eventos/$E1" | grep -c 'name="nome"'  →  1
deslogado: curl "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}'   →  303
deslogado: curl "$WEB/organizador/eventos/$E1" | grep -c 'Jazz no Porão'        →  0
```

Esperado: logado → o formulário de edição aparece (`name="nome"` ≥ 1); deslogado → `303` (redireciona ao
login) e o nome do evento não aparece (`0`). Confere.

## X02 — E02 F1→F4 (publicar torna o evento comprável com preço/lotação cadastrados)

**Veredito: APROVADO**

```
curl "$WEB/" | grep -c 'Jazz no Porão'                       →  1
curl -H "X-Api-Key: *** " $API/api/partner/events \
  | jq '.[]|select(.id=="'$E1'")|{priceCents,availableSeats}'
  →  { "priceCents": 15000, "availableSeats": 0 }
psql: select preco_centavos,lotacao,(...ocupadas...) from eventos where id='$E1';
  →  15000 | 3 | 3
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em limit 1;
  →  10000
```

Esperado: aparece na vitrine/API com `priceCents` e `availableSeats` coerentes com o cadastro (R02/R05); a
primeira compra grava o `preco_centavos` do evento. No ponto em que o X02 roda, o cadastro do evento é
**preço 15000** (mudado no F1-C6) e **lotação 3 com 3 ocupadas** → `priceCents=15000` confere com o cadastro,
e `availableSeats = lotação − ocupadas = 3 − 3 = 0` confere com R05. A primeira compra foi feita quando o
preço era `10000`, e gravou `10000`. Consistente em todo o encadeamento.

## X06 — E06 F1→F5 (rascunho fora da API; publicado aparece com `availableSeats`)

**Veredito: APROVADO**

```
# $DRAFT em draft:
curl -H "X-Api-Key: *** " $API/api/partner/events \
  | jq 'map(select(.id=="'$DRAFT'"))|length'                 →  0

POST /organizador/eventos/$DRAFT/publicar                    →  HTTP 303
curl -H "X-Api-Key: *** " $API/api/partner/events \
  | jq '.[]|select(.id=="'$DRAFT'")|.availableSeats'         →  5
psql: select status,lotacao from eventos where id='$DRAFT';  →  published | 5
```

Esperado: draft → `0` ocorrências; após publicar → aparece com `availableSeats` = vagas disponíveis (lotação
5, 0 ocupadas → `5`). Confere.

## X08 — E08 F1→F6 (a página de gestão hospeda o check-in; cancelado mostra "Evento cancelado")

**Veredito: APROVADO**

```
# E1 publicado — a página de gestão hospeda o check-in:
curl -b orgA "$WEB/organizador/eventos/$E1" | grep -Eio 'codigo|check-?in'
  →  Check-in / check-in / … / codigo / codigo / codigo   (formulário de check-in presente)

# evento cancelado ($EC próprio deste item):
EC=evt_sgvgz4
POST /organizador/eventos/$EC/publicar   →  HTTP 303
POST /organizador/eventos/$EC/cancelar   →  HTTP 303
curl -b orgA "$WEB/organizador/eventos/$EC" | grep -c 'Evento cancelado'   →  4
psql: select status from eventos where id='$EC';  →  cancelled
```

Esperado: a página de gestão contém o formulário de check-in (campo de código); em evento cancelado aparece
`Evento cancelado`. Confere.

## X11 — E11 F1→F7 (só evento publicado pode ser cancelado)

**Veredito: APROVADO**

```
psql: select status from eventos where id='$DRAFT_CANCEL';            →  draft
POST /organizador/eventos/$DRAFT_CANCEL/cancelar                      →  HTTP 400
psql: select status from eventos where id='$DRAFT_CANCEL';            →  draft   (continua draft)
POST /organizador/eventos/$E1/cancelar   (E1 published)              →  HTTP 303
psql: select status from eventos where id='$E1';                      →  cancelled
```

Esperado: cancelar um `draft` → `400` e status segue `draft`; cancelar um `published` → `303` e
`status=cancelled`. Confere.

## X15 — E15 F1→F8 (o painel aparece na mesma página de gestão)

**Veredito: APROVADO**

```
curl -b orgA "$WEB/organizador/eventos/$E1" \
  | grep -Ei 'confirmados|pendentes|receita|estornados'
<div><dt>Confirmados</dt><dd class="numero" data-painel="confirmados">0</dd></div>
<div><dt>Pendentes</dt><dd class="numero" data-painel="pendentes">0</dd></div>
<div><dt>Receita</dt><dd class="numero" data-painel="receita">R$ 0,00</dd></div>
<div><dt>Estornados</dt><dd class="numero" data-painel="estornados">3</dd></div>
      republicado. Os ingressos confirmados viraram estornados e os pendentes,
curl -o /dev/null -w '%{http_code}'   →  200
```

Esperado: a mesma página de `GET /organizador/eventos/{id}` traz o bloco do painel, para o organizador dono.
Confere (os números refletem o estado: `$E1` foi cancelado no X11, então os 3 ingressos aparecem como
estornados).

## X19 — E19 F4→F1 (a disponibilidade que F1 usa é a que F4 deriva)

**Veredito: APROVADO** (rodado ao pé da letra — o item cria, publica e usa o **próprio** evento)

```
EX19=evt_ssyr6v   (criado por orgA, lotação 3, preço R$ 100,00)
POST /organizador/eventos/$EX19/publicar                                  →  HTTP 303

compra 1 (0001, confirma em 2–5 s)  →  HTTP 202
sleep 6
compra 2 (0004, fica pendente 30–40 s)  →  HTTP 202
psql: select status,count(*) from ingressos where evento_id='$EX19' group by status;
  status    | count
------------+-------
 confirmed  |     1
 pending    |     1
psql: select count(*) ... where status in ('pending','confirmed');   →  2   (a pending ocupa, R05)

POST /organizador/eventos/$EX19/editar (lotacao=1)   →  HTTP 400
POST /organizador/eventos/$EX19/editar (lotacao=2)   →  HTTP 303
psql: select lotacao from eventos where id='$EX19';  →  2
```

Esperado: `400` para a lotação 1 e `303` para a 2, **no evento próprio do item**; duas ocupadas porque a
`pending` conta (R05), e essa derivação é `vagas_ocupadas` de F4. **Confere**: `400` e `303` como o contrato
espera, com a contagem de ocupadas vindo de F4. O defeito da rodada 4 (o `$E1` já cancelado pelo X11) **não
se repete** — o item é autossuficiente.

## X20 — E20 F1→F2 (a guarda de F2 recorta o evento pelo carregamento de F1)

**Veredito: APROVADO** (rodado ao pé da letra — o item cria, publica e usa o **próprio** evento)

```
EX20=evt_pr3k9c   (criado por orgA, lotação 2)
POST /organizador/eventos/$EX20/publicar                                  →  HTTP 303
curl -c /tmp/catraca-f1-orgB.txt -d 'email=bruno...&senha=...' $WEB/entrar →  HTTP 303  (sessão de B)

# 1) evento de A, visto por B logado — e por A
curl -b orgB "$WEB/organizador/eventos/$EX20" -o /dev/null -w '%{http_code}'   →  404
curl -b orgB "$WEB/organizador/eventos/$EX20" | grep -c 'E_X20'                 →  0
curl -b orgA "$WEB/organizador/eventos/$EX20" | grep -c 'name="nome"'           →  1
# 2) um evento que NÃO existe responde igual
curl -b orgA "$WEB/organizador/eventos/evt_nao_existe" -o /dev/null -w '%{http_code}'   →  404
```

Esperado: B, **logado**, recebe `404` — e **não** `403`, que denunciaria que o recurso existe —, sem o nome do
evento no corpo; A recebe o formulário. E o id inexistente responde **igual**: é essa indistinção que mostra
o caminho (F2 carregando o evento com `carregar_evento` de F1 e tratando "não é deste organizador" como "não
existe"). **Confere nos quatro**: `404` para B no evento de A, `0` de vazamento do nome, `1` formulário para
A, e `404` no id inexistente. O defeito da rodada 4 (o `$E1` cancelado, cuja página não traz o formulário)
**não se repete**.

---

## Testes da feature

```
$ docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_f1_eventos.py
................................                                         [100%]
32 passed in 2.24s

$ docker compose --profile testes run --rm testes \
    pytest -q /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 7.03s
```

## Itens não verificáveis por comando (do próprio contrato)

- **"A página de gestão é a mesma que hospeda todas as ações"** (F1-C7): provado o que o HTML presente contém
  (blocos de editar/cancelar/check-in na URL do evento e `publicar` na mesma URL quando em rascunho); a
  inspeção do template confirma que é **um** documento que faz `{% include %}` de `organizador/_painel.html`
  (F8), `organizador/_checkin.html` (F6) e `organizador/_cancelamento.html` (F7) — não há rotas separadas por
  ação.
- **"O cancelamento é irreversível"** (parte de X11, R11): não há flag observável direta; verificado pelo
  próprio par `400`/`303` e pelos status no banco.
- **Fuso do `datetime-local`** (decisão 4): não há critério HTTP direto; observou-se apenas que o instante
  salvo em UTC (`2027-01-16 00:00:00+00`) corresponde ao `2027-01-15T21:00` informado.

## Resumo

| Item | Veredito |
|---|---|
| F1-C1 | aprovado |
| F1-C2 | aprovado |
| F1-C3 | aprovado |
| F1-C4 | aprovado |
| F1-C5 | aprovado (sequencial + corrida `2 passed`) |
| F1-C6 | aprovado |
| F1-C7 | aprovado |
| X01 | aprovado |
| X02 | aprovado |
| X06 | aprovado |
| X08 | aprovado |
| X11 | aprovado |
| X15 | aprovado |
| X19 | aprovado (rodado literal, no evento próprio do item) |
| X20 | aprovado (rodado literal, no evento próprio do item) |

**15 aprovados / 0 reprovados.** Nenhum item deixou de ser executado. Os 15 itens foram rodados por comando,
na ordem do documento, contra o produto no worktree, com o `$E1` criado pelo próprio F1-C1 e publicado pelo
F1-C4. Nenhum defeito de produto foi encontrado e **nenhum achado novo de contrato**: a correção do PR #26
resolveu a ordenação de X19/X20 — os dois itens agora criam, publicam e usam o próprio evento e conferem ao
pé da letra.
