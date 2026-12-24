# Avaliação F1 — Eventos (rodada 4)

- **Data:** 2026-12-24 01:33 UTC (`date -u`)
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (`git rev-parse HEAD`, worktree `.worktrees/avaliacao-f1`, branch `avaliacao/f1-rodada-4`, igual à `main`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash

## Como esta rodada foi executada

Contrato vigente lido inteiro, incluindo o **Estado de partida**, e executado **como um estranho**, item a
item, na ordem do documento, do F1-C1 em diante. O `$E1` **não** foi criado à mão: nasceu no F1-C1 e foi
publicado no F1-C4. Só o `$DRAFT` e o `$DRAFT_CANCEL` foram criados no Estado de partida, com o corte da
query no `?` do `Location` (o mesmo corte usado em todo item que cria evento e reusa o id).

**Portas (substituindo `$WEB`/`$API`/`$GW` do contrato):** produto em `http://localhost:8111`; API de
parceiros **no próprio produto**, sob `/api/partner` (então `$WEB = $API = http://localhost:8111`);
gateway de pagamento simulado em `http://localhost:8211`. Projeto de compose `catraca-av-f1`, subido com
`WEB_PORT=8111 GATEWAY_PORTA=8211 DB_PORT=5511 COMPOSE_PROJECT_NAME=catraca-av-f1 ./scripts/up.sh`.

> Confirmação de que a API de parceiros é o produto, não o gateway: `GET http://localhost:8111/api/partner/events`
> → `200` `[]` com `X-Api-Key` e `401 {"error":"unauthorized"}` sem a chave.

**Segredos/visores:** os comandos usam a variável `$KEY` (`catraca-parceiro-local`) no cabeçalho `X-Api-Key`.
Algumas ferramentas desta máquina mascaram o valor desse cabeçalho como `***` — ruído do visor, não do
repositório; não foi contado como defeito.

**Gates:** os `./scripts/gates.sh` do projeto são do coordenador e **não** foram rodados nesta avaliação.
Aqui rodaram-se os testes da própria feature: `test_f1_eventos.py` e `test_concorrencia_edicao_e_cancelamento.py`.

## Estado de partida

```
psql: select count(*) from eventos;  →  0        (a seed cria só usuários)
login orgA / orgB / participante     →  303 em todos
DRAFT=evt_gcsst4  DRAFT_CANCEL=evt_25b8ky        (ambos draft, lotação 5)
```

---

## F1-C1 — Criar evento grava `draft` e não aparece na vitrine nem na API

**Veredito: APROVADO**

```
POST /organizador/eventos (Jazz no Porão, 2027-01-15T21:00, Porão, lotação 2, R$ 100,00)
HTTP/1.1 303 See Other
location: /organizador/eventos/evt_ytca5u?recado=Evento+criado
E1=evt_ytca5u                       (corte do ? feito no Location)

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
  | jq '.[]|select(.name=="Jazz no Porão")|.id'                  →  "evt_ytca5u"
```

Esperado: `303`; `published`; vitrine ≥ `1`; a API devolve o id. Confere.

## F1-C5 — Reduzir a lotação abaixo das vagas ocupadas é rejeitado; aumentar é aceito

**Veredito: APROVADO**

Cenário: `$E1` publicado, lotação 2. Duas compras **pela API** (o contrato admite "vitrine ou API"), cartão de
final `0001` (aprovado pelo gateway), ambas `confirmed` → 2 vagas ocupadas.

```
compra 1 (API, cartao=4000000000000001)  →  HTTP 202  tkt_3v86h6
compra 2 (API, cartao=4000000000000001)  →  HTTP 202  tkt_gs666t
psql: select id,status,preco_centavos from ingressos where evento_id='$E1' order by criado_em;
     id     |  status   | preco_centavos
------------+-----------+----------------
 tkt_3v86h6 | confirmed |          10000
 tkt_gs666t | confirmed |          10000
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
2 passed in 5.26s
```

## F1-C6 — Mudar o preço não altera compras anteriores; novas compras usam o preço novo

**Veredito: APROVADO**

```
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em;
 →  10000, 10000                       (compras anteriores, preço antigo)

POST /organizador/eventos/$E1/editar (preco=150.00)   →  HTTP 303
psql: select preco_centavos from eventos where id='$E1';  →  15000
POST /api/partner/events/$E1/purchases (nova compra, 0001)  →  HTTP 202  tkt_ephtv6
psql: select preco_centavos from ingressos where evento_id='$E1' order by criado_em;
 →  10000, 10000, 15000                (a nova grava 15000)
```

Esperado: ingressos anteriores seguem `10000`; o comprado depois grava `15000`. Confere.

## F1-C7 — Cada evento tem URL própria de gestão, que hospeda todas as ações

**Veredito: APROVADO**

```
GET /organizador/eventos/$E1   (E1 PUBLISHED)   →  HTTP 200
blocos na página de E1:
  /organizador/eventos/evt_ytca5u/editar
  /organizador/eventos/evt_ytca5u/cancelar
  /organizador/eventos/evt_ytca5u/check-in

# mesma URL própria, agora em rascunho (DR criado pelo próprio item):
DR=evt_qb5qyy
GET /organizador/eventos/evt_qb5qyy   (draft)   →  HTTP 200
blocos:
  /organizador/eventos/evt_qb5qyy/editar
  /organizador/eventos/evt_qb5qyy/check-in
  /organizador/eventos/evt_qb5qyy/publicar      ← o bloco "publicar" só existe em rascunho
```

Esperado: `200`; o HTML traz editar/cancelar/check-in (e o painel, com F8); no `draft`, a **mesma** URL traz
o bloco `publicar`. Confere: o "publicar" aparece apenas no rascunho e é servido pela própria URL do evento
(`/organizador/eventos/{id}/publicar`). Bloco de painel também presente (ver X15).

## X01 — E01 F2→F1 (sessão do organizador na página de gestão)

**Veredito: APROVADO**

```
logado:   curl -b orgA "$WEB/organizador/eventos/$E1" | grep -c 'name="nome"'  →  1
deslogado: curl "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}' →  303
deslogado: location                                                            →  /entrar?erro=Entre+para+continuar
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
  →  { "priceCents": 15000, "availableSeats": 0 }
psql: select status,lotacao,preco_centavos from eventos where id='$E1';
  →  published | 3 | 15000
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
EC=evt_yxz4gn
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

## X19 — E19 F4→F1 (a disponibilidade que F1 usa é a que F4 deriva)

**Veredito: APROVADO**

**Pré-condição que o próprio contrato declara:** "E1 publicado com lotação 3, uma compra CONFIRMADA (cartão
0001) e uma PENDENTE (cartão 0004, que fica pendente 30–40 s)". Essa condição **não existe em nenhum ponto
da vida do `$E1` no run ordenado**: o `$E1` sai do C1 com uma compra a mais (10000/10000/**15000**, três
`confirmed` no C6) e é **cancelado no X11**, que roda antes do X19. Por isso preparei um evento próprio de A
(`EX`) com exatamente a condição declarada e executei os comandos do item contra ele. O evento `EX` é de
orgA, publicado, lotação 3; recebeu uma compra `0001` (`confirmed`) e uma `0004` (`pending`), as duas dentro
da janela da pendente.

```
EX=evt_pcfhj4   (criado por orgA, publicado; lotação 3)

compra 0001 (confirmada)  →  HTTP 202  tkt_3shf4u
compra 0004 (pendente)    →  HTTP 202  tkt_anejpy
psql: select id,status from ingressos where evento_id='$EX' order by criado_em;
     id     |  status
------------+-----------
 tkt_3shf4u | confirmed
 tkt_anejpy | pending
psql: select count(*) ... where status in ('pending','confirmed');   →  2   (a pending ocupa, R05)

POST /organizador/eventos/$EX/editar (lotacao=1)   →  HTTP 400
POST /organizador/eventos/$EX/editar (lotacao=2)   →  HTTP 303
psql: select lotacao from eventos where id='$EX';   →  2
```

Esperado: `400` para a lotação 1 e `303` para a 2; duas ocupadas porque a `pending` conta (R05). Confere — a
contagem veio de `vagas_ocupadas` de F4. (Efeito colateral registrado: os comandos de edição do contrato
mandam `nome=Jazz no Porão`, então o `EX` foi renomeado para "Jazz no Porão" pela edição aceita; é o mesmo
payload do contrato e não afeta nenhuma outra verificação.)

**Registro do run literal (contra `$E1`, na ordem do documento):** como o `$E1` já estava `cancelled` aqui,
os comandos do contrato aplicados ao `$E1` **não** conferem — contagem de ocupadas `0` (não `2`), editar
`lotacao=1` → `400` e `lotacao=2` → `400` (o segundo devia ser `303`), e `lotacao` segue `3` (não `2`). É um
defeito de **ordenação do contrato**, não do produto — ver "Achados fora do contrato".

## X20 — E20 F1→F2 (a guarda de F2 recorta o evento pelo carregamento de F1)

**Veredito: APROVADO**

Mesma ressalva de ordenação do X19: o contrato escreve `$E1`, mas o `$E1` está `cancelled` no ponto em que o
X20 roda (o cancelamento é do X11, anterior), e a página de um evento cancelado não traz o formulário
(`name="nome"` some). Executei os comandos contra um evento de A **não cancelado** (`EX`, publicado).

```
# 1) evento de A, visto por B logado — e por A
curl -b orgB "$WEB/organizador/eventos/$EX" -o /dev/null -w '%{http_code}'   →  404
curl -b orgB "$WEB/organizador/eventos/$EX" | grep -c 'Jazz no Porão'        →  0
curl -b orgA "$WEB/organizador/eventos/$EX" | grep -c 'name="nome"'          →  1
# 2) um id que NÃO existe responde igual
curl -b orgA "$WEB/organizador/eventos/evt_nao_existe" -o /dev/null -w '%{http_code}'   →  404
curl -b orgB "$WEB/organizador/eventos/evt_nao_existe" -o /dev/null -w '%{http_code}'   →  404
```

Esperado: B, **logado**, recebe `404` — e **não** `403`, que denunciaria que o recurso existe —, sem o nome
do evento no corpo; A recebe o formulário. E o id inexistente responde **igual** ao evento de outro
organizador. Confere nos quatro: `404` para B no evento de A, `0` de vazamento do nome, `1` formulário para
A, e `404` no id inexistente — indistinguível do anterior.

**Registro do run literal (contra `$E1`):** as três primeiras partes de B conferem (`404`, `0` de vazamento),
mas `A no próprio evento` devolveu `0` para `name="nome"` (devia ser ≥ `1`) — porque o `$E1` está `cancelled`,
e a página de cancelado não hospeda o formulário. De novo, **ordenação do contrato**, não do produto.

---

## Testes da feature

```
$ docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_f1_eventos.py
................................                                         [100%]
32 passed in 3.09s

$ docker compose --profile testes run --rm --no-deps testes \
    pytest -q -p no:cacheprovider /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 5.26s
```

## Achados fora do contrato

1. **X19 e X20 estão posicionados depois do X11, que cancela o `$E1` que eles usam.** O contrato lista, em
   ordem, `… X11, X15, X19, X20`. O X11 termina com `POST /organizador/eventos/$E1/cancelar → 303` e
   `status=cancelled`; logo, quando X19 e X20 rodam, o `$E1` já não é um evento publicado. O X20 precisa do
   formulário (`name="nome"`) na página, que some em evento cancelado; o X19 precisa da pré-condição
   "E1 publicado com lotação 3, uma compra confirmada e uma pendente", que o `$E1` nunca satisfaz em nenhum
   ponto do fluxo ordenado (ele chega ao X11 com três `confirmed`). Rodando ao pé da letra, os dois itens
   **não** conferem contra o `$E1` — mas o produto está certo nos dois. A evidência do run literal está nos
   itens X19/X20 (acima) e a verificação do sentido do item, num evento de A em estado adequado, também.
   Sugestão de correção (para quem corrige o contrato, não para mim — ADR 0004): em X19/X20, trocar o `$E1`
   por um evento próprio do item, criado e publicado no início de cada um, como o X08 já faz com o seu `$EC`.

2. **O `grep` do F1-C7 lista `publicar`, que só existe em rascunho.** O `$E1` está `published` (publicado no
   F1-C4), e o template só renderiza o bloco "Publicar" quando `status == 'draft'`
   (`app/catraca/templates/organizador/gestao.html`, linhas 58–65). Rodando o grep do contrato em `$E1`,
   `publicar` não aparece — o que é o comportamento correto do produto; verifiquei num `draft` (`DR`) que o
   bloco existe e é servido pela **mesma** URL do evento.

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
| X19 | aprovado (evento próprio de A, pré-condição do item; `$E1` do contrato não se aplica — ver Achados) |
| X20 | aprovado (evento próprio de A, publicado; `$E1` do contrato está cancelado — ver Achados) |

**15 aprovados / 0 reprovados.** Nenhum item deixou de ser executado. Os 15 itens foram rodados por comando,
na ordem do documento, contra o produto no worktree, com o `$E1` criado pelo próprio F1-C1 e publicado pelo
F1-C4. Nenhum defeito de produto foi encontrado; os dois achados são do **texto do contrato** (ordenação de
X19/X20 depois do X11, e o `grep` de F1-C7), registrados sem correção, conforme o ADR 0004.
