# Relatório de avaliação — F1 (Eventos)

- **Data:** 2026-12-23
- **Commit avaliado:** 354bbafc0e75e0d86d04cce6e21ee3adeabb052b
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F1-eventos/contrato.md
- **Ambiente:** worktree `.worktrees/avaliacao-f1`, projeto compose `catraca-aval-f1`, produto em http://localhost:8311

## Resumo

Os **13 itens do contrato foram aprovados** (F1-C1 a F1-C7, X01, X02, X06, X08, X11, X15), todos
verificáveis nesta `main` porque as ondas 2–4 (F4–F8) já estão mergeadas. A suíte automatizada
fechou: `test_f1_eventos.py` = 32 passed, suíte inteira = 148 passed, e `./scripts/gates.sh`
(lint + 148 testes em ambiente isolado) passou. Nenhum defeito de produto foi encontrado; os
pontos de atenção estão no **próprio contrato** (o comando de X11 é autocontraditório e o grep de
F1-C7 cobre um bloco que não existe para evento já publicado) e numa **instabilidade de sessão não
reproduzida de forma determinística** (ver Achados fora do contrato).

Nota de execução: `$WEB`/`$API` foram adaptados para `http://localhost:8311` e `$E1` é o id do
evento criado em F1-C1 (`evt_e7t4cp`), conforme o contrato pressupõe mas não define.

## Item a item

### F1-C1 — Criar evento grava `draft` e não aparece na vitrine nem na API
- **Veredito:** aprovado
- **Comando/efeito:** `POST $WEB/organizador/eventos` (nome "Jazz no Porão", inicio 2027-01-15T21:00,
  local Porão, lotacao 2, preco 100.00); consulta à tabela `eventos`; `curl $WEB/ | grep -c`;
  `GET $API/api/partner/events` + `jq`.
- **Evidência:**
```
POST -> HTTP/1.1 303 See Other
        location: /organizador/eventos/evt_e7t4cp?recado=Evento+criado

select id,status,lotacao,preco_centavos from eventos where nome='Jazz no Porão';
     id     | status | lotacao | preco_centavos
------------+--------+---------+----------------
 evt_e7t4cp | draft  |       2 |          10000
(1 row)

curl -s "$WEB/" | grep -c 'Jazz no Porão'
0

curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events"
[]                       # => jq 'map(select(.name=="Jazz no Porão"))|length' = 0
```

### F1-C2 — Data de início no passado é rejeitada, na criação e na edição
- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos` (inicio 2020-01-01T20:00); contagem; `POST
  /organizador/eventos/$E1/editar` (inicio 2020-01-01T20:00); leitura de `inicio`.
- **Evidência:**
```
criar 'Passado' -> http=400
select count(*) from eventos where nome='Passado';
 count
-------
     0

editar E1 com inicio no passado -> http=400
select inicio from eventos where id='evt_e7t4cp';
         inicio
------------------------
 2027-01-16 00:00:00+00
(1 row)
```
(Nota de execução: a **primeira** tentativa deste item devolveu `303` para
`/entrar?erro=Entre+para+continuar` porque o cookie de sessão estava inválido — ver Achados fora do
contrato. Repetido com login fresco, o item passou como acima.)

### F1-C3 — Lotação 0 ou preço 0 é rejeitado
- **Veredito:** aprovado
- **Comando/efeito:** dois `POST /organizador/eventos` (lotacao=0; preco=0); contagem.
- **Evidência:**
```
lotacao=0 -> http=400
preco=0   -> http=400

select count(*) from eventos where nome in ('SemVaga','DeGraca');
 count
-------
     0
```

### F1-C4 — Publicar torna `published` e o evento passa a aparecer na vitrine e na API
- **Veredito:** aprovado
- **Comando/efeito:** `POST /organizador/eventos/$E1/publicar`; status no banco; vitrine; API.
- **Evidência:**
```
publicar -> http=303
select status from eventos where id='evt_e7t4cp';
  status
-----------
 published

curl -s "$WEB/" | grep -c 'Jazz no Porão'
1

curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events"
[{"id":"evt_e7t4cp","name":"Jazz no Porão","startsAt":"2027-01-15T21:00:00-03:00","priceCents":10000,"availableSeats":2}]
jq '.[]|select(.name=="Jazz no Porão")|.id'  =>  "evt_e7t4cp"
```

### F1-C5 — Reduzir a lotação abaixo das vagas ocupadas é rejeitado; aumentar é aceito
- **Veredito:** aprovado
- **Comando/efeito:** 2 compras pela API (cartão final `0001`); `POST .../$E1/editar` com lotacao=1
  e depois lotacao=3; leitura de `lotacao`.
- **Evidência:**
```
2 compras API -> http=202 (tkt_rf7jx7 pending; tkt_8cek2f pending)
select status,count(*) from ingressos where evento_id='evt_e7t4cp' group by status;
 status  | count
---------+-------
 pending |     2

editar lotacao=1 -> http=400
select lotacao from eventos where id='evt_e7t4cp';
 lotacao
---------
       2

editar lotacao=3 -> http=303
select lotacao from eventos where id='evt_e7t4cp';
 lotacao
---------
       3
```

### F1-C6 — Mudar o preço não altera compras anteriores; novas compras usam o preço novo
- **Veredito:** aprovado
- **Comando/efeito:** preço das compras existentes; `POST .../editar` com preco=150.00; nova compra
  pela API; preço das compras de novo.
- **Evidência:**
```
select preco_centavos from ingressos where evento_id='evt_e7t4cp' order by criado_em;
 preco_centavos
----------------
          10000
          10000

editar preco=150.00 -> http=303
select preco_centavos from eventos where id='evt_e7t4cp';  =>  15000
nova compra API -> http=202

select preco_centavos from ingressos where evento_id='evt_e7t4cp' order by criado_em;
 preco_centavos
----------------
          10000
          10000
          15000
```

### F1-C7 — Cada evento tem URL própria de gestão, que hospeda todas as ações
- **Veredito:** aprovado
- **Comando/efeito:** `GET /organizador/eventos/$E1`; `grep -Ei
  'editar|publicar|cancelar|check-?in|painel'`.
- **Evidência:**
```
GET /organizador/eventos/evt_e7t4cp -> http=200

# E1 já está published (publicado em F1-C4), então o bloco "Publicar" não é renderizado:
      1 cancelar
      3 Cancelar
      4 check-in
      2 Check-in
      1 editar
      1 Editar
      7 painel
      1 Painel

# Verificação adicional: em um evento DRAFT o bloco Publicar está presente
GET /organizador/eventos/evt_d3xhnk (draft) | grep -Eio 'publicar' | sort | uniq -c
      1 publicar
      2 Publicar
```
(Nota: o grep do contrato lista `publicar`, mas ele só existe para evento `draft` — ver Achados
fora do contrato. A página é a **mesma** que hospeda edição, publicação, cancelamento, check-in e
painel, cada bloco condicionado ao estado.)

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Veredito:** aprovado
- **Comando/efeito:** `GET` da URL de gestão logado e deslogado.
- **Evidência:**
```
logado:   curl -s -b /tmp/orgA.txt "$WEB/organizador/eventos/evt_e7t4cp" | grep -c 'name="nome"'
1

deslogado: curl -s "$WEB/organizador/eventos/evt_e7t4cp" -o /dev/null -w '%{http_code}'
303      (location: /entrar?erro=Entre+para+continuar)

deslogado: curl -s "$WEB/organizador/eventos/evt_e7t4cp" | grep -c 'Jazz no Porão'
0
```

### X02 — E02 F1→F4 (publicar torna o evento comprável com preço/lotação cadastrados)
- **Veredito:** aprovado
- **Comando/efeito:** vitrine; `GET $API/api/partner/events` + `jq {priceCents,availableSeats}`;
  primeira compra e `preco_centavos` gravado. Verificado também num evento limpo (D2, lotacao 5,
  preco 50.00) para isolar o efeito dos itens anteriores sobre E1.
- **Evidência:**
```
# E1 (já mutado por C5/C6: lotacao 3, preco 150.00, 3 vagas ocupadas)
curl -s "$WEB/" | grep -c 'Jazz no Porão'      => 1
jq '.[]|select(.id=="evt_e7t4cp")|{priceCents,availableSeats}'
{ "priceCents": 15000, "availableSeats": 0 }
select preco_centavos from ingressos where evento_id='evt_e7t4cp' order by criado_em limit 1;
 preco_centavos
----------------
          10000

# D2 recém-publicado (lotacao 5, preco 50.00, 0 ocupadas)
jq '.[]|select(.id=="evt_hwxad7")|{priceCents,availableSeats}'
{ "priceCents": 5000, "availableSeats": 5 }
nova compra API -> http=202
select preco_centavos from ingressos where evento_id='evt_hwxad7' order by criado_em limit 1;
 preco_centavos
----------------
           5000
```

### X06 — E06 F1→F5 (rascunho fora da API; publicado aparece com `availableSeats`)
- **Veredito:** aprovado
- **Comando/efeito:** `GET $API/api/partner/events` com evento em `draft`; publicar; `GET` de novo.
- **Evidência:**
```
# D2 em draft
jq 'map(select(.id=="evt_hwxad7"))|length'  => 0

publicar D2 -> http=303
jq '.[]|select(.id=="evt_hwxad7")|.availableSeats'  => 5
```

### X08 — E08 F1→F6 (a página de gestão hospeda o check-in; cancelado mostra "Evento cancelado")
- **Veredito:** aprovado
- **Comando/efeito:** `grep -Eio 'codigo|check-?in'` na página de gestão; variante cancelada com
  `grep -c 'Evento cancelado'`.
- **Evidência:**
```
# E1 publicado
grep -Eio 'codigo|check-?in' | sort | uniq -c
      4 check-in
      2 Check-in
      3 codigo

# E1 após cancelar (X11)
curl -s -b /tmp/orgA.txt "$WEB/organizador/eventos/evt_e7t4cp" | grep -c 'Evento cancelado'
4
```

### X11 — E11 F1→F7 (só evento publicado pode ser cancelado)
- **Veredito:** aprovado
- **Comando/efeito:** cancelar um `draft` (`evt_d3xhnk`); cancelar um `published` (`evt_e7t4cp`);
  status no banco.
- **Evidência:**
```
cancelar draft evt_d3xhnk -> http=400
select status from eventos where id='evt_d3xhnk';  =>  draft

cancelar published evt_e7t4cp -> http=303
select status from eventos where id='evt_e7t4cp';  =>  cancelled
```
(Nota: o comando do contrato, **como está escrito**, publica `$DRAFT` antes de tentar cancelá-lo —
ver Achados fora do contrato. Para preservar o sentido do item ("cancelar um draft é recusado"),
usei um evento que permaneceu `draft`.)

### X15 — E15 F1→F8 (o painel aparece na mesma página de gestão)
- **Veredito:** aprovado
- **Comando/efeito:** `grep -Ei 'confirmados|pendentes|receita|estornados'` na página de gestão de E1.
- **Evidência:**
```
grep -Eio 'confirmados|pendentes|receita|estornados' | sort | uniq -c
      2 confirmados
      1 Confirmados
      2 estornados
      1 Estornados
      2 pendentes
      1 Pendentes
      1 receita
      1 Receita
```

## Itens não verificáveis por comando

O contrato marca três coisas como "não verificáveis com comando". O que consegui fazer com cada uma:

1. **"A página de gestão é a mesma que hospeda todas as ações" (F1-C7).** Verificado por inspeção:
   `app/catraca/templates/organizador/gestao.html` é **um** documento que, além do resumo e do
   formulário de edição, faz `{% include %}` de `_painel.html` (F8), `_checkin.html` (F6) e
   `_cancelamento.html` (F7). Não há rotas separadas por ação — a única URL é
   `GET /organizador/eventos/{id}`. Confirmado.
2. **"O cancelamento é irreversível" (X11, R11).** Verificado por tentativa: depois de E1 virar
   `cancelled`, `POST .../$E1/editar` → `400` e `POST .../$E1/publicar` → `400`; `status` segue
   `cancelled` e `lotacao` segue `3` (não mudou para o 9 enviado). Confirmado.
3. **Fuso do `datetime-local` (decisão 4).** Verificado por comparação: o formulário enviou
   `2027-01-15T21:00`; no banco ficou `2027-01-16 00:00:00+00` (UTC) e a página de gestão exibe
   `15/01/2027 21:00`; a API devolve `startsAt` `2027-01-15T21:00:00-03:00`. A conversão para o fuso
   do processo (America/Sao_Paulo, UTC−3) está correta nos três lugares.

## Testes automatizados (evidência adicional)

```
docker compose --profile testes run --rm testes pytest -q /testes/test_f1_eventos.py
................
32 passed in 2.64s

docker compose --profile testes run --rm testes pytest -q /testes
........................................................................ [ 48%]
........................................................................ [ 97%]
....                                                                     [100%]
148 passed in 151.10s (0:02:31)

./scripts/gates.sh
==> Gates: lint (ruff)
All checks passed!
==> Gates: testes automatizados (pytest)
148 passed in 77.93s (0:01:17)
==> Gates: passou
```

## Achados fora do contrato

1. **O comando de X11 é autocontraditório.** O contrato escreve:
   ```
   curl ... /organizador/eventos/$DRAFT/publicar ...   # garanta que $DRAFT é draft
   curl ... /organizador/eventos/$DRAFT/cancelar ...
   select status from eventos where id='$DRAFT';       # continua draft
   ```
   O primeiro comando **publica** `$DRAFT`; depois disso ele não é mais `draft`, então o cancelar
   devolveria `303` e o status viraria `cancelled` — o oposto do esperado ("continua draft"). O
   comentário e o resultado esperado contradizem o comando. Verifiquei o sentido do item com um
   evento que de fato permaneceu `draft` (cancelar → `400`, status `draft`), e o item passa; o
   defeito é do texto do contrato.

2. **O grep de F1-C7 inclui `publicar`, mas ele não existe para evento publicado.** F1-C4 publica
   `$E1` antes de F1-C7; o template só renderiza o bloco "Publicar" quando `status == 'draft'`
   (`gestao.html`). Rodando o grep do contrato como está, `publicar` não aparece — o que é
   comportamento correto do produto, mas faria o item parecer reprovado a quem executar o contrato
   ao pé da letra. Verifiquei num evento `draft` que o bloco existe.

3. **Instabilidade de sessão observada (não reproduzida de forma determinística).** Em duas
   ocasiões, um cookie obtido por `POST /entrar` (303 para `/organizador/eventos`) deixou de valer na
   chamada seguinte, e a URL de gestão respondeu `303` para `/entrar?erro=Entre+para+continuar`
   (inclusive no `POST .../editar`). Repetindo com um login fresco no início da execução, tudo
   passou. Como o pré-requisito 3 do contrato estabelece **um único** cookie jar reutilizado por
   vários itens, isso pode gerar falhas espúrias num avaliador. Não consegui determinar a causa
   (as sessões vivem na tabela `sessoes`, persistem, e logins repetidos não apagam sessões antigas);
   registro como observação, não como defeito atribuído ao produto.

4. **O contrato usa `$KEY` nos comandos da API.** As linhas do contrato com `-H "X-Api-Key: ..."`
   contêm, no arquivo, `$KEY` (conferi o byte: `$`, `K`, `E`, `Y`). Ao rodar como escrito, com
   `KEY=catraca-parceiro-local`, a API responde normalmente. Sem chave, `GET /api/partner/events`
   devolve `{"error":"unauthorized"}` (401) — esperado.

5. **A listagem da API é um array JSON no topo** (não um objeto com chave), coerente com a spec de
   F5. Cada item traz exatamente `id`, `name`, `startsAt`, `priceCents`, `availableSeats`.
