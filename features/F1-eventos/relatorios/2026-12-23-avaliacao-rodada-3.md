# Avaliação F1 — Eventos (rodada 3)

- **Data:** 2026-12-24 00:02 UTC (`date -u`)
- **Commit avaliado:** `f90735c2e8a6e8333de56807788891095c196bde` (`git rev-parse HEAD`, worktree `.worktrees/avaliacao-f1`, branch em `HEAD` destacado)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash

## Como esta rodada foi executada

Contrato vigente lido inteiro, incluindo o **Estado de partida**, e executado **como um estranho**, item a
item, na ordem do documento, do F1-C1 em diante. O `$E1` **não** foi criado à mão: nasceu no F1-C1 e foi
publicado no F1-C4. Só o `$DRAFT` e o `$DRAFT_CANCEL` foram criados no Estado de partida, com o corte da
query no `?` do `Location` (o mesmo corte usado em todo item que cria evento e reusa o id).

**Portas (substituindo `$WEB`/`$API`/`$GW` do contrato):** produto em `http://localhost:8111`; API de
parceiros **no próprio produto**, sob `/api/partner` (então `$WEB = $API = http://localhost:8111`);
gateway de pagamento simulado em `http://localhost:8211`. Projeto de compose `catraca-av1`, subido com
`WEB_PORT=8111 GATEWAY_PORTA=8211 DB_PORT=5511 COMPOSE_PROJECT_NAME=catraca-av1 GATEWAY_SPEED=normal`.

> Confirmação de que a API de parceiros é o produto, não o gateway: `GET http://localhost:8111/api/partner/events`
> → `200` `[]` com `X-Api-Key` e `401` sem a chave; `GET http://localhost:8211/api/partner/events` → `404`.

**Segredos/visores:** os comandos usam a variável `$KEY` (`catraca-parceiro-local`) no cabeçalho `X-Api-Key`.
Algumas ferramentas desta máquina mascaram o valor desse cabeçalho como `***` — ruído do visor, não do
repositório; não foi contado como defeito.

**Contexto de terceiro (não fui eu):** os `./scripts/gates.sh` do projeto foram rodados pelo coordenador,
em outro commit. **Não** foram rodados nesta avaliação (conforme instrução). Aqui rodaram-se os testes da
feature: `test_f1_eventos.py` e `test_concorrencia_edicao_e_cancelamento.py`.

**Observação de execução (registrada por transparência, não é defeito do produto):** na primeira tentativa
o F1-C5 foi montado com compras pagas com um cartão de final desconhecido (`4111…1111`), que o gateway
**recusa**: em ~2–4,5 s os ingressos viravam `declined` e as vagas eram liberadas, de modo que reduzir a
lotação passou a ser legítimo. A avaliação foi refeita do zero, com o ambiente recriado (`down -v` + `up`),
e o F1-C5 montado com compras que **ficam ocupando vaga** (cartão de final `0001`, que o gateway aprova;
ingressos ficam `confirmed`). A tabela de decisão está em `gateway/gateway/regras.py`.

## Estado de partida

```
psql: select count(*) from eventos;  →  0        (a seed cria só usuários)
DRAFT=evt_t6sfgj  DRAFT_CANCEL=evt_8enxn3        (ambos draft, lotação 5)
```

---

## F1-C1 — Criar evento grava `draft` e não aparece na vitrine nem na API

**Veredito: APROVADO**

```
POST /organizador/eventos (Jazz no Porão, 2027-01-15T21:00, Porão, lotação 2, R$ 100,00)
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_ms8gbt?recado=Evento+criado
E1=evt_ms8gbt                       (corte do ? feito no Location)

psql: select status,lotacao,preco_centavos from eventos where nome='Jazz no Porão';
 status | lotacao | preco_centavos
--------+---------+----------------
 draft  |       2 |          10000

curl "$WEB/" | grep -c 'Jazz no Porão'                            →  0
curl -H "X-Api-Key: $KEY" "$API/api/partner/events" \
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
 2027-01-16 00:00:00+00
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
curl -H "X-Api-Key: $KEY" "$API/api/partner/events" \
  | jq '.[]|select(.name=="Jazz no Porão")|.id'                  →  "evt_ms8gbt"
```

Esperado: `303`; `published`; vitrine ≥ `1`; a API devolve o id. Confere.

## F1-C5 — Reduzir a lotação abaixo das vagas ocupadas é rejeitado; aumentar é aceito

**Veredito: APROVADO**

Cenário: `$E1` publicado, lotação 2. Duas compras com cartão de final `0001` (aprovado pelo gateway),
ambas `confirmed` → 2 vagas ocupadas.

```
compra 1 (vitrine, cartao=4000000000000001)  →  HTTP 303
compra 2 (vitrine, cartao=4000000000000001)  →  HTTP 303
psql: select id,status,preco_centavos from ingressos where evento_id='$E1' order by criado_em;
     id     |  status   | preco_centavos
------------+-----------+----------------
 tkt_f8hhrw | confirmed |          10000
 tkt_xpry7w | confirmed |          10000
psql: select count(*) ... where status in ('pending','confirmed')   →  2 (ocupadas)

POST /organizador/eventos/$E1/editar (lotacao=1)   →  HTTP 400
psql: select lotacao from eventos where id='$E1';  →  2      (segue 2)
POST /organizador/eventos/$E1/editar (lotacao=3)   →  HTTP 303
psql: select lotacao from eventos where id='$E1';  →  3
```

Esperado (sequencial): reduzir para 1 → `400` e lotação segue `2`; aumentar para 3 → `303` e lotação vira `3`.
Confere.

**Corrida (o encontro com F4):** teste da corrida em verde.

```
$ docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 7.61s
```

## F1-C6 — Mudar o preço não altera compras anteriores; novas compras usam o preço novo

**Veredito: APROVADO**

```
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em;
 →  10000, 10000                       (compras anteriores, preço antigo)

POST /organizador/eventos/$E1/editar (preco=150.00)   →  HTTP 303
psql: select preco_centavos from eventos where id='$E1';  →  15000
POST /eventos/$E1/compras (nova compra)               →  HTTP 303
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em;
 →  10000, 10000, 15000                (a nova grava 15000)
```

Esperado: ingressos anteriores seguem `10000`; o comprado depois grava `15000`. Confere.

## F1-C7 — Cada evento tem URL própria de gestão, que hospeda todas as ações

**Veredito: APROVADO**

```
GET /organizador/eventos/$E1   (E1 PUBLISHED)   →  HTTP 200
blocos na página de E1:
  /organizador/eventos/evt_ms8gbt/editar
  /organizador/eventos/evt_ms8gbt/cancelar
  /organizador/eventos/evt_ms8gbt/check-in

# mesma URL própria, agora em rascunho (DR criado pelo próprio item):
DR=evt_pgth96
blocos na página de DR (draft):
  /organizador/eventos/evt_pgth96/editar
  /organizador/eventos/evt_pgth96/check-in
  /organizador/eventos/evt_pgth96/publicar      ← o bloco "publicar" só existe em rascunho
```

Esperado: `200`; o HTML traz editar/cancelar/check-in (e o painel, com F8); no `draft`, a **mesma** URL traz
o bloco `publicar`. Confere: o "publicar" aparece apenas no rascunho e é servido pela própria URL do evento
(`/organizador/eventos/{id}/publicar`). Bloco de painel também presente (ver X15).

## X01 — E01 F2→F1 (sessão do organizador na página de gestão)

**Veredito: APROVADO**

```
logado:   curl -b orgA "$WEB/organizador/eventos/$E1" | grep -c 'name="nome"'  →  1
deslogado: curl "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}' →  303
deslogado: curl "$WEB/organizador/eventos/$E1" | grep -c 'Jazz no Porão'      →  0
```

Esperado: logado → o formulário de edição aparece (`name="nome"` ≥ 1); deslogado → `303` (redireciona ao
login) e o nome do evento não aparece (`0`). Confere.

## X02 — E02 F1→F4 (publicar torna o evento comprável com preço/lotação cadastrados)

**Veredito: APROVADO**

```
curl "$WEB/" | grep -c 'Jazz no Porão'                       →  1
curl -H "X-Api-Key: $KEY" "$API/api/partner/events" \
  | jq '.[]|select(.id=="'$E1'")|{priceCents,availableSeats}'
  →  {"priceCents":15000,"availableSeats":0}
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em limit 1;
  →  10000
```

Esperado: aparece na vitrine/API com `priceCents` e `availableSeats` coerentes com o cadastro (R02/R05); a
primeira compra grava o `preco_centavos` do evento. No ponto do contrato em que o X02 roda, o cadastro do
evento é **preço 15000** (mudado no F1-C6) e **lotação 3 com 3 ocupadas** → `priceCents=15000` confere com o
cadastro, e `availableSeats = lotação − ocupadas = 3 − 3 = 0` confere com R05. A primeira compra foi feita
quando o preço era `10000`, e gravou `10000`. Consistente em todo o encadeamento.

## X06 — E06 F1→F5 (rascunho fora da API; publicado aparece com `availableSeats`)

**Veredito: APROVADO**

```
# $DRAFT em draft:
curl -H "X-Api-Key: $KEY" "$API/api/partner/events" \
  | jq 'map(select(.id=="'$DRAFT'"))|length'                 →  0

POST /organizador/eventos/$DRAFT/publicar                    →  HTTP 303
curl -H "X-Api-Key: $KEY" "$API/api/partner/events" \
  | jq '.[]|select(.id=="'$DRAFT'")|.availableSeats'         →  5
psql: select status,lotacao from eventos where id='$DRAFT';  →  published | 5
```

Esperado: draft → `0` ocorrências; após publicar → aparece com `availableSeats` = vagas disponíveis (lotação
5, 0 ocupadas → `5`). Confere.

## X08 — E08 F1→F6 (a página de gestão hospeda o check-in; cancelado mostra "Evento cancelado")

**Veredito: APROVADO**

```
# E1 publicado — a página de gestão hospeda o check-in:
curl -b orgA "$WEB/organizador/eventos/$E1" | grep -Eio 'codigo|check-?in' | sort | uniq -c
      4 check-in
      2 Check-in
      3 codigo

# evento cancelado ($EC próprio deste item):
EC=evt_tgubfc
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
```

Esperado: a mesma página de `GET /organizador/eventos/{id}` traz o bloco do painel, para o organizador dono.
Confere (os números refletem o estado: `$E1` foi cancelado no X11, então os 3 ingressos aparecem como
estornados).

---

## Testes da feature

```
$ docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_f1_eventos.py
................................                                         [100%]
32 passed in 2.79s

$ docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 7.61s
```

## Itens não verificáveis por comando (do próprio contrato)

- **"A página de gestão é a mesma que hospeda todas as ações"** (F1-C7): provado o que o HTML presente
  contém (blocos de editar/cancelar/check-in na URL do evento e `publicar` na mesma URL quando em rascunho);
  garantir que é o *mesmo documento* e não páginas separadas exigiria ler CSS/rotas — não foi feito por
  comando.
- **"O cancelamento é irreversível"** (parte de X11): não há flag observável direta; verificado pelo próprio
  par `400`/`303` e pelos status no banco.
- **Fuso do `datetime-local`**: não há critério HTTP direto; observou-se apenas que o instante salvo em UTC
  (`2027-01-16 00:00:00+00`) corresponde ao `2027-01-15T21:00` informado.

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

**13 aprovados / 0 reprovados.** Nenhum item deixou de ser executado. Os 13 itens foram rodados por comando,
na ordem do documento, contra o produto no worktree, com o `$E1` criado pelo próprio F1-C1 e publicado pelo
F1-C4.
