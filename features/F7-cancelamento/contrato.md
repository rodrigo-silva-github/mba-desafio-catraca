# Contrato — F7 Cancelamento do evento

**Onda:** 4
**Provê:** o cancelamento irreversível de evento publicado, com a transição em massa
`confirmed → refunded` e `pending → cancelled`, a blindagem contra resposta tardia do gateway (que
vive em F3, handoff E13) e a disponibilidade zero.
**Consome:** F1 (transição `published → cancelled`), F4 (ingressos a transicionar), F3 (resposta
tardia que não pode mudar status) e F2 (guarda de organizador).
**Relações cobertas:** E11 (F1→F7, X11), E12 (F4→F7, X12), E13 (F3→F7, X13), E14 (F2→F7, X14) e
E17 (F7→F8, X17 — registrado também no contrato de F8).

## Pré-requisitos de ambiente

- Subida: `./scripts/up.sh`. Derrubar: `./scripts/down.sh`. Gates: `./scripts/gates.sh`.
- Endereços: `$WEB=http://localhost:8000`; `$API=http://localhost:8000`; página de gestão em
  `$WEB/organizador/eventos/{id}` (R04).
- Contas da seed: organizador A, organizador B (e participante). Chave da API em `$KEY`. Sessões em
  `/tmp/catraca-f7-cookA.txt`/`/tmp/catraca-f7-cookB.txt`.
- Os arquivos de cookie (`/tmp/catraca-f7-*.txt`) são **privados desta feature de propósito**: assim a
  avaliação de F7 não colide com a de outra feature — nem com outra execução de F7 — na mesma máquina.
- Estado de partida: ver a seção **Estado de partida** abaixo — a seed cria só os usuários.

## Estado de partida

A **seed cria só os usuários** — os ids deste contrato têm de ser criados antes. Ele usa: **E1** e
**E4** (de A, publicados), **E_DRAFT** (de A, rascunho) e **E3** (de A, publicado) com três ingressos
comprados **antes** do cancelamento — **T5** (cartão `…0003`, lento, o gateway **aprova**), **T5b**
(cartão `…0004`, lento, o gateway **recusa**) e **T6** (cartão `…0001`, confirma em 2–5 s; código
**C6**) —, mais **T7** (cartão `…0002`, recusa rápida, para o X12). O cancelamento em si é o F7-C1.

**Caminho rápido — o Fluxo do avaliador.** Rodar uma vez, do diretório do repositório:

```bash
WEB=$WEB KEY=$KEY ./scripts/fluxo-do-avaliador.sh
```

Leva ~3 min (esperas de 30 e 45 s de propósito) e imprime os ids que cria. Ele já cobre o caso do
`…0003` (**T5** cancelado apesar da resposta tardia de aprovação, passos 12/14) e deixa **E3**
cancelado com **T6** estornado, **E4** esgotado e **E1** publicado. Para o caso do `…0004` (X13) e os
demais ids, use o caminho manual.

**Caminho manual — exatamente o estado deste contrato.**

```bash
export WEB=http://localhost:8000
export API=$WEB
export KEY=catraca-parceiro-local
export GW=http://localhost:8099     # gateway simulado (para inspecionar as cobranças no X13)
JAR_A=/tmp/catraca-f7-cookA.txt
JAR_B=/tmp/catraca-f7-cookB.txt
MES_QUE_VEM=$(date -d "+1 month" +%Y-%m-%dT20:00 2>/dev/null || python3 -c 'import datetime as d; print((d.date.today()+d.timedelta(days=31)).isoformat()+"T20:00")')   # `date -d` é do GNU date; no macOS a data sai do python3
NOME_E3="E3 - Workshop"

curl -s -c "$JAR_A" -o /dev/null -d 'email=ana.organizadora@catraca.dev&senha=organizador123' "$WEB/entrar"
curl -s -c "$JAR_B" -o /dev/null -d 'email=bruno.organizador@catraca.dev&senha=organizador123' "$WEB/entrar"

criar() {  # nome lotacao preco -> id do evento
  curl -s -b "$JAR_A" -c "$JAR_A" -D - -o /dev/null -X POST "$WEB/organizador/eventos" \
    --data-urlencode "nome=$1" --data-urlencode "inicio=$MES_QUE_VEM" \
    --data-urlencode "local=Bar do Zé" --data-urlencode "lotacao=$2" --data-urlencode "preco=$3" \
  | grep -i '^location:' | sed 's#.*/organizador/eventos/##; s/?.*//' | tr -d '\r'
}
publicar() { curl -s -b "$JAR_A" -o /dev/null -X POST "$WEB/organizador/eventos/$1/publicar"; }
status_ticket() { curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$1" | jq -r '.status'; }
# `espera_status` consulta até o status virar, com teto generoso: o critério é o TEMPO (medido logo
# adiante, em segundos), não a paciência da sondagem — a mesma função que os contratos de F3 e F4
# definem. Sem ela, um comando de F7-C2 chamava algo que o contrato não definia.
espera_status() {  # $1=ticket $2=alvo $3=limite_s
  local fim=$(( $(date +%s) + $3 )) s
  while :; do
    s=$(status_ticket "$1")
    [ "$s" = "$2" ] && { echo "$s"; return 0; }
    [ "$(date +%s)" -ge "$fim" ] && { echo "$s (não virou $2 em $3 s)"; return 1; }
    sleep 0.5
  done
}
comprar_api() { curl -s -X POST "$API/api/partner/events/$1/purchases" \
  -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
  -d "{\"buyerEmail\":\"$2@example.com\",\"cardNumber\":\"$3\"}" | jq -r '.ticketId'; }

E1=$(criar "E1 - Jazz no Porão" 5 "100,00"); publicar "$E1"     # usado no X14
E4=$(criar "E4 - Rajada" 5 "10,00"); publicar "$E4"            # usado no F7-C4
E_DRAFT=$(criar "E_DRAFT - Ensaio" 5 "50,00")                  # usado no X11 (rascunho)

E3=$(criar "$NOME_E3" 5 "50,00"); publicar "$E3"               # alvo do cancelamento
T5=$(comprar_api "$E3" t5 4000000000000003)    # aprova lento
T5b=$(comprar_api "$E3" t5b 4000000000000004)  # recusa lento
T6=$(comprar_api "$E3" t6 4000000000000001)    # confirma rápido
T7=$(comprar_api "$E3" t7 4000000000000002)    # recusa rápida (X12)
sleep 8   # T6 -> confirmed, T7 -> declined

echo "E1=$E1 E4=$E4 E_DRAFT=$E_DRAFT E3=$E3 T5=$T5 T5b=$T5b T6=$T6 T7=$T7"
```

**A janela dos cartões lentos.** T5 (`…0003`) e T5b (`…0004`) só estão `pending` nos 30–40 s
seguintes à compra: rode o cancelamento (F7-C1) **dentro dessa janela**. Se o gateway já respondeu,
T5 vira `confirmed` (e o cancelamento o estorna) e T5b vira `declined` — o item X13, que prova a
corrida da resposta tardia, deixa de exercitar o caso `pending → cancelled`.

## Itens verificáveis

### F7-C1 — Cancelar tira da vitrine e da API; compra posterior dá `404 event_not_available`
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/cancelar" -w '\n%{http_code}\n'
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c --arg e "$E3" 'map(select(.id==$e))'   # []
  curl -s "$WEB/" | grep -c "$NOME_E3"                                                          # 0
  curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E3/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x@example.com","cardNumber":"4000000000000001"}'
  ```
- **Esperado:** a listagem da API e a vitrine não mais trazem E3; a compra pela API responde
  `404 {"error":"event_not_available"}`.
- **Evidência a arquivar:** a resposta do cancelamento, a listagem filtrada e o 404.

### F7-C2 — Em até 10 s, confirmados → refunded e pendentes → cancelled
- **Comando / efeito observável:** logo após cancelar E3, conferir T6 e T5 (T5 é a compra `…0003` feita
  antes do cancelamento e que ainda não completou 30 s).
  ```
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T6" | jq -r '.status'   # refunded
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T5" | jq -r '.status'   # cancelled
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status, count(*) from ingressos where evento_id='$E3' group by status;"
  ```
- **Esperado:** T6 (`confirmed`) vira `refunded` e T5 (`pending`) vira `cancelled` em **até 10 s** após o
  cancelamento — e o tempo é **medido**, não presumido: o relógio começa no POST do cancelamento de E3
  (F7-C1) e para quando os dois status viram.
  ```
  INICIO=$(date +%s)       # imediatamente ANTES do POST do cancelamento (F7-C1); segundos bastam, e
                           # `date +%s` existe em qualquer lugar (`%N` é extensão do GNU date)
  espera_status "$T6" refunded 10
  espera_status "$T5" cancelled 10
  echo "gastou $(( $(date +%s) - INICIO )) s"     # tem de ser <= 10
  ```
- **Evidência a arquivar:** os dois status, o tempo gasto em ms e a contagem por status no banco.

### F7-C3 — Irreversível: não edita nem republica
- **Comando / efeito observável:**
  ```
  # o editar exige o formulário COMPLETO (nome, inicio, local, lotacao, preco); mandar só o nome
  # seria recusado por campo faltando e a recusa não poderia ser atribuída ao cancelamento.
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/editar" \
    --data-urlencode "nome=$NOME_E3" --data-urlencode "inicio=$MES_QUE_VEM" \
    --data-urlencode "local=Bar do Zé" --data-urlencode "lotacao=5" --data-urlencode "preco=50,00" \
    -w '\n%{http_code}\n' -o /dev/null   # recusa
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/publicar" -w '\n%{http_code}\n' -o /dev/null  # recusa
  docker compose exec -T db psql -U catraca -d catraca -c "select status from eventos where id='$E3';"   # cancelled
  ```
- **Esperado:** edição e publicação recusadas; o evento permanece `cancelled`; o botão de editar não
  aparece na página.
- **Evidência a arquivar:** as duas recusas e o `status` no banco.

### F7-C4 — Só o organizador dono cancela
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f7-cookB.txt -X POST "$WEB/organizador/eventos/$E4/cancelar" -w '\n%{http_code}\n'   # E4 é de A → recusa
  docker compose exec -T db psql -U catraca -d catraca -c "select status from eventos where id='$E4';"  # published
  ```
- **Esperado:** B recebe recusa; o evento de A permanece `published` e nenhum dado de A vaza.
- **Evidência a arquivar:** a recusa e o `status` inalterado.

### X11 — Só evento `published` pode ser cancelado
> Cross-feature da aresta E11 (F1→F7). **Pressupõe F1 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** com um evento **E_DRAFT** (rascunho), tentar cancelar.
  ```
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E_DRAFT/cancelar" -w '\n%{http_code}\n'   # recusa
  docker compose exec -T db psql -U catraca -d catraca -c "select status from eventos where id='$E_DRAFT';"  # draft
  ```
- **Esperado:** cancelar rascunho é recusado; o evento continua `draft` e nem aparece na vitrine/API.
- **Evidência a arquivar:** a recusa e o `status`.

### X12 — Os ingressos transicionados são exatamente os que F4 criou
> Cross-feature da aresta E12 (F4→F7). **Pressupõe F4 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** no evento cancelado, listar os ingressos por status; incluir o caso
  de um ingresso `declined` (cartão `…0002`, recusa rápida) **antes** de cancelar.
  ```
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status, count(*) from ingressos where evento_id='$E3' group by status order by status;"
  ```
- **Esperado:** os `confirmed` de E3 viraram `refunded`; os `pending` viraram `cancelled`; os `declined`
  permanecem `declined` (não mudam). Nenhum ingresso de outro evento é afetado.
- **Evidência a arquivar:** a contagem por status de E3 e a linha de um `declined` intocado.

### X13 — As duas respostas tardias (`…0003` e `…0004`) não ressuscitam o ingresso
> Cross-feature da aresta E13 (F3→F7). **Pressupõe F3 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** **T5** (cartão `…0003`, lento, o gateway **aprova**) e **T5b**
  (cartão `…0004`, lento, o gateway **recusa**) foram comprados **antes** do cancelamento de E3 (F7-C1)
  e o gateway só respondeu **depois** dele. Aos 45 s da compra de T5:
  ```
  sleep 45
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T5"  | jq -r '.status'   # cancelled
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T5b" | jq -r '.status'   # cancelled
  # a resposta do gateway chegou de fato — e com o resultado que a tabela manda:
  ref5=$(docker compose exec -T db psql -U catraca -d catraca -tAc "select referencia_pagamento from ingressos where id='$T5'")
  ref5b=$(docker compose exec -T db psql -U catraca -d catraca -tAc "select referencia_pagamento from ingressos where id='$T5b'")
  curl -s "$GW/cobrancas" | jq -c --arg r "$ref5"  '.[] | select(.referencia==$r) | {final_cartao, resultado, entregue, entregue_em}'   # 0003 approved, entregue:true
  curl -s "$GW/cobrancas" | jq -c --arg r "$ref5b" '.[] | select(.referencia==$r) | {final_cartao, resultado, entregue, entregue_em}'   # 0004 declined, entregue:true
  ```
- **Esperado:** o gateway grava **`approved`** na cobrança de T5 (`…0003`) e **`declined`** na de T5b
  (`…0004`) — as duas chegaram **depois** do cancelamento — e **os dois ingressos continuam
  `cancelled`**. A resposta tardia **não** muda o status (blindagem em `aplicar_resultado`, F3).
  As duas cobranças têm ainda **`entregue: true`** (com `entregue_em` preenchido no gateway): sem isso
  o item seria fraco — um produto que **nunca entregasse** o callback deixaria o ingresso `cancelled`
  do mesmo jeito e passaria. Com `entregue`, a prova é o caminho inteiro: a resposta chegou ao produto
  e o produto a ignorou.
- **Evidência a arquivar:** os dois status (`cancelled`), as duas cobranças no gateway
  (`approved`/`declined`) e o `entregue`/`entregue_em` de cada uma.

### X14 — Organizador B recebe recusa; o evento de A continua publicado
> Cross-feature da aresta E14 (F2→F7). **Pressupõe F2 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f7-cookB.txt -X POST "$WEB/organizador/eventos/$E1/cancelar" -w '\n%{http_code}\n'   # recusa
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c "map(select(.id==\"$E1\")) | length"  # 1
  ```
- **Esperado:** B recebe recusa; E1 (de A) continua publicado e presente na API.
- **Evidência a arquivar:** a recusa e a presença de E1 na listagem.

### X17 (parte de F7) — Estornados e Vagas disponíveis no painel do evento cancelado
> Cross-feature da aresta E17 (F7→F8). **Verificação plena no contrato de F8.** Registrada aqui porque
> o cancelamento é a causa. Verificável na onda 4 (com F8 na `main`).
- **Comando / efeito observável:** abrir o painel de E3 após o cancelamento.
- **Esperado:** Estornados = número de confirmados que E3 tinha antes de cancelar; Vagas disponíveis 0.
- **Evidência a arquivar:** o bloco do painel de E3.

## Mapa critério → item

| Critério (PRD) | Item do contrato |
|---|---|
| F7-C1 | F7-C1 — Sai da vitrine/API e compra dá 404 |
| F7-C2 | F7-C2 — Confirmados→refunded, pendentes→cancelled em ≤10 s |
| F7-C3 | F7-C3 — Irreversível |
| F7-C4 | F7-C4 — Só o dono cancela |
| X11 (E11) | X11 — Só `published` cancela |
| X12 (E12) | X12 — Transição exata dos ingressos |
| X13 (E13) | X13 — As duas respostas tardias não ressuscitam |
| X14 (E14) | X14 — B recusado, evento de A publicado |
| X17 (E17) | X17 (parte de F7) — Estornados e Vagas 0 (pleno em F8) |

## Itens não verificáveis com comando

- **"Em até 10 segundos"** é um limite temporal; o comando mede o estado logo após o request. A
  garantia estrita é que a transição é síncrona (no request), o que torna a janela irrelevante na
  prática, mas o avaliador deve observar o prazo cronometrando.
- **A blindagem E13 depende de F3:** se `aplicar_resultado` não consultar o estado do evento, este item
  independe de F7 e reprova em F3 — por isso X13 também deve constar do contrato de F3.
