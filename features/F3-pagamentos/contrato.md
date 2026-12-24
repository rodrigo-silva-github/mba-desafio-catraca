# Contrato — F3 Pagamentos

- **Onda:** 1
- **Provê:** o gateway simulado (serviço `gateway`) e, no produto, o caminho assíncrono —
  `pagamentos.cliente.solicitar_cobranca`, `pagamentos.cliente.validar_cartao`,
  `pagamentos.webhook.aplicar_resultado` e a rota `POST /internos/pagamentos/callback`.
- **Consome:** o ingresso `pending` + referência de cobrança criados por **F4** (`abrir_compra`); o
  estado `cancelled` do evento de **F1**/**F7** para não ressuscitar ingresso de evento cancelado.
- **Relações cobertas:** E04, E05, E13 (itens X04, X05, X13 abaixo).

## Pré-requisitos de ambiente

1. Subir tudo (produto + banco + gateway) com a seed:
   ```
   ./scripts/up.sh
   ```
2. Endereços e credenciais:
   ```
   WEB=http://localhost:8000
   API=http://localhost:8000
   GATEWAY=http://localhost:8099                # gateway simulado: GET /saude, GET /cobrancas
   KEY=catraca-parceiro-local                  # chave de parceiro (X-Api-Key)
   ORG_A_EMAIL=ana.organizadora@catraca.dev; ORG_A_SENHA=organizador123
   PART_EMAIL=paula.participante@catraca.dev;  PART_SENHA=participante123
   curl -s -c /tmp/catraca-f3-orgA.txt -b /tmp/catraca-f3-orgA.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$ORG_A_EMAIL" --data-urlencode "senha=$ORG_A_SENHA" -o /dev/null
   curl -s -c /tmp/catraca-f3-part.txt -b /tmp/catraca-f3-part.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null
   ```
   Os arquivos de cookie (`/tmp/catraca-f3-*.txt`) são **privados desta feature de propósito**: assim
   a avaliação de F3 não colide com a de outra feature — nem com outra execução de F3 — rodando ao
   mesmo tempo na mesma máquina.
3. Modo padrão (o do avaliador) com os atrasos da tabela do brief:
   ```
   grep -E 'GATEWAY_SPEED' .env.example compose.yaml    # normal é o padrão
   ```
4. Helpers usados nos itens:
   ```
   psql_catraca() { docker compose exec -T db psql -U catraca -d catraca -c "$1"; }
   # cria e publica um evento com o organizador A; imprime o id
   novo_evento() {  # $1=lotacao $2=preco $3=nome
     local loc id
     loc=$(curl -s -b /tmp/catraca-f3-orgA.txt -X POST "$WEB/organizador/eventos" \
       --data-urlencode "nome=$3" --data-urlencode "inicio=2027-06-01T20:00" \
       --data-urlencode "local=Bar" --data-urlencode "lotacao=$1" --data-urlencode "preco=$2" \
       -o /dev/null -w '%{redirect_url}')
     id=$(echo "$loc" | grep -o 'evt_[A-Za-z0-9]*' | head -1)
     curl -s -b /tmp/catraca-f3-orgA.txt -X POST "$WEB/organizador/eventos/$id/publicar" -o /dev/null
     echo "$id"
   }
   compra_api() {  # $1=evento $2=cartao -> imprime o ticketId
     curl -s -X POST "$API/api/partner/events/$1/purchases" -H "X-Api-Key: $KEY" \
       -H 'Content-Type: application/json' \
       -d "{\"buyerEmail\":\"t@example.com\",\"cardNumber\":\"$2\"}" | jq -r .ticketId
   }
   status_ticket() { curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$1" | jq -r .status; }
   referencia_do_ingresso() {  # $1=ingresso -> referencia_pagamento (o que o gateway registra)
     docker compose exec -T db psql -U catraca -d catraca -tAc \
       "select referencia_pagamento from ingressos where id='$1';"; }
   atraso_ms_do_gateway() {  # $1=referencia -> o atraso que o gateway SORTOU e devolveu no 202
     curl -s "$GATEWAY/cobrancas" \
       | jq -r --arg r "$1" '.[]|select(.referencia==$r)|.atraso_ms'; }
   espera_status() {  # $1=ticket $2=alvo $3=limite_s — consulta até virar (teto generoso)
     local fim=$(( $(date +%s) + $3 )) s
     while :; do
       s=$(status_ticket "$1")
       [ "$s" = "$2" ] && { echo "$s"; return 0; }
       [ "$(date +%s)" -ge "$fim" ] && { echo "$s (não virou $2 em $3 s)"; return 1; }
       sleep 0.5
     done
   }
   # ATENÇÃO: use um evento com lotação folgada por item; cada compra ocupa uma vaga.
   ```

## Itens verificáveis

### F3-C1 — O gateway decide pelo final do cartão
- **Comando / efeito observável:**
  ```
  EC=$(novo_evento 10 10.00 "Cartoes F3-C1")
  T1=$(compra_api $EC 4000000000000001); T2=$(compra_api $EC 4000000000000002)
  TX=$(compra_api $EC 4000000000000009)
  sleep 6
  for T in $T1 $T2 $TX; do echo "$T -> $(status_ticket $T)"; done
  # cartões lentos (30-40 s): checar depois de 40 s
  T3=$(compra_api $EC 4000000000000003); T4=$(compra_api $EC 4000000000000004)
  sleep 41
  echo "$T3 -> $(status_ticket $T3)"; echo "$T4 -> $(status_ticket $T4)"
  ```
- **Esperado:** `0001 → confirmed`; `0002 → declined`; `0009` (outro final) → `declined`; `0003 →
  confirmed`; `0004 → declined`. (brief)
- **Evidência a arquivar:** a lista `ticket -> status` das duas rodadas.

### F3-C2 — O atraso padrão segue a tabela do brief
- **Comando / efeito observável:** o `atraso_ms` é **sorteado no instante da solicitação** e volta
  **na hora** no `202` do gateway (fica registrado em `GET $GATEWAY/cobrancas`). Ler esse valor prova a
  faixa da tabela de forma determinística, sem depender de acertar a janela aleatória com um `sleep`
  único — que erra quando o atraso cai na borda (ex.: 39,6 s para o `…0003`).
  ```
  EC=$(novo_evento 10 10.00 "Cartoes F3-C2")
  T=$(compra_api $EC 4000000000000001)                       # aprova; 2–5 s na tabela
  atraso_ms_do_gateway "$(referencia_do_ingresso $T)"        # 2000..5000
  TL=$(compra_api $EC 4000000000000003)                      # aprova; 30–40 s na tabela
  atraso_ms_do_gateway "$(referencia_do_ingresso $TL)"       # 30000..40000
  # e a transição de fato acontece — espera com folga, consultando até virar:
  echo "0001 -> $(espera_status $T  confirmed 10)"           # confirmed (teto 10 s p/ 2–5 s)
  echo "0003 -> $(espera_status $TL confirmed 50)"           # confirmed (teto 50 s p/ 30–40 s)
  ```
- **Esperado:** o `atraso_ms` de `…0001` está na faixa **2000–5000 ms** e o de `…0003` na faixa
  **30000–40000 ms** — é exatamente o valor que o gateway usa para agendar o callback, então a leitura
  prova a tabela do brief **imediatamente e sem sorteio**. Em seguida `…0001` chega a `confirmed`
  dentro do teto de 10 s e `…0003` dentro do teto de 50 s (a espera tem folga de propósito; o que se
  prova é a faixa do atraso, não uma latência exata). O modo padrão é `normal`. (brief)
- **Evidência a arquivar:** os dois `atraso_ms`, as duas transições e o `GATEWAY_SPEED` vigente.

### F3-C3 — A compra é respondida sem esperar o gateway
- **Comando / efeito observável:**
  ```
  EC=$(novo_evento 10 10.00 "Cartoes F3-C3")
  time curl -s -o /tmp/catraca-f3-r.json -w '%{http_code}\n' -X POST "$API/api/partner/events/$EC/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"t@example.com","cardNumber":"4000000000000003"}'
  jq -r .status /tmp/catraca-f3-r.json
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status from ingressos where id='$(jq -r .ticketId /tmp/catraca-f3-r.json)';"
  ```
- **Esperado:** `202` em bem menos que os 30 s do cartão `0003`; resposta `status: "pending"` e o
  ingresso no banco `pending`. (R06)
- **Evidência a arquivar:** o tempo do `time`, o corpo e o status no banco.

### F3-C4 — Aprovado vira `confirmed`; recusado vira `declined` e libera a vaga
- **Comando / efeito observável:** (verificável a partir da **onda 2**, com F4 no ar)
  ```
  EC=$(novo_evento 1 10.00 "Cartoes F3-C4")
  T=$(compra_api $EC 4000000000000002); sleep 6
  echo "$(status_ticket $T)"                                             # declined
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select count(*) from ingressos where evento_id='$EC' and status in ('pending','confirmed');"  # 0 (vaga livre)
  T2=$(compra_api $EC 4000000000000001); sleep 6; echo "$(status_ticket $T2)"   # confirmed
  ```
- **Esperado:** recusa → `declined` e as vagas ocupadas voltam a `0`; aprovação → `confirmed`. (R08)
- **Evidência a arquivar:** os status e a contagem de ocupadas.

### F3-C5 — O callback é idempotente
- **Comando / efeito observável:**
  ```
  EC=$(novo_evento 5 10.00 "Cartoes F3-C5")
  T=$(compra_api $EC 4000000000000001); sleep 6; echo "antes: $(status_ticket $T)"   # confirmed
  REF=$(docker compose exec -T db psql -U catraca -d catraca -tAc "select referencia_pagamento from ingressos where id='$T';")
  curl -s -X POST "$WEB/internos/pagamentos/callback" -H 'Content-Type: application/json' \
    -d '{"referencia":"'$REF'","resultado":"approved"}' -o /dev/null -w '%{http_code}\n'   # 2ª aplicação
  echo "depois: $(status_ticket $T)"
  docker compose exec -T db psql -U catraca -d catraca -c "select status from ingressos where id='$T';"
  ```
- **Esperado:** após aplicar o mesmo resultado de novo (e mesmo um `resultado` contrário), o status
  **não** muda: segue `confirmed`. (R08)
- **Evidência a arquivar:** os status antes/depois e o código HTTP do callback.

### F3-C6 — Resposta tardia após cancelamento não muda o status
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  EC=$(novo_evento 5 10.00 "Cartoes F3-C6"); T=$(compra_api $EC 4000000000000003)  # aprova, mas lento
  curl -s -b /tmp/catraca-f3-orgA.txt -X POST "$WEB/organizador/eventos/$EC/cancelar" -o /dev/null          # < 30 s da compra
  sleep 45                                                                           # o gateway já respondeu
  status_ticket $T                                                                   # cancelled (não confirmed)
  ```
- **Esperado:** o ingresso continua `cancelled` 45 s depois — a aprovação tardia não o confirma. Depende
  de F7 (onda 4). (R11)
- **Evidência a arquivar:** o status final e o horário do cancelamento/da resposta.

### F3-C7 — O modo padrão roda sem nenhuma chave real
- **Comando / efeito observável:**
  ```
  grep -RIn -Ei 'stripe|mercadopago|pagarme|api[_-]?key.*pag|secret.*pay' app gateway compose.yaml .env.example \
    || echo 'nenhuma chave de pagamento'
  ./scripts/up.sh >/dev/null 2>&1 && echo 'subiu no modo simulado'
  ```
- **Esperado:** nenhuma referência a provedor real de pagamento e a única chave é a de parceiro
  (`PARTNER_API_KEY`); o produto sobe e vende no modo simulado. (harness)
- **Evidência a arquivar:** a saída do `grep` e a mensagem de subida.

### F3-C8 — Cartão fora do formato de 16 dígitos é rejeitado antes de criar ingresso
- **Comando / efeito observável:** (vitrine = onda 2; API = onda 3)
  ```
  EC=$(novo_evento 5 10.00 "Cartoes F3-C8")
  # API:
  curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$EC/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"t@example.com","cardNumber":"123"}'                              # 422 invalid_request
  # vitrine (participante logado):
  curl -s -b /tmp/catraca-f3-part.txt -X POST "$WEB/eventos/$EC/compras" \
    --data-urlencode 'cartao=123' -o /dev/null -w '%{http_code}\n'                      # 400
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select count(*) from ingressos where evento_id='$EC';"                                 # 0
  ```
- **Esperado:** API → `422 {"error":"invalid_request"}`; vitrine → `400`; **nenhum** ingresso criado
  (contagem `0`). (brief)
- **Evidência a arquivar:** os códigos HTTP e a contagem.

### X04 — E04 F4→F3 (o gateway recebe a solicitação logo após a compra)
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depois do merge de F4)
  ```
  EC=$(novo_evento 5 10.00 "Cartoes X04")
  T=$(compra_api $EC 4000000000000003)     # aprovado, mas o callback só vem em 30-40 s
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status,referencia_pagamento from ingressos where id='$T';"
  ```
- **Esperado:** imediatamente após a compra o ingresso está `pending` e `referencia_pagamento` **não é
  nulo** (o produto obteve a referência, provando que o gateway foi acionado). Depende de F4 (onda 2)
  criar o ingresso e chamar `solicitar_cobranca`. (R06)
- **Evidência a arquivar:** a linha do banco.

### X05 — E05 F3→F4 (aprovado sai de `pending` para `confirmed` em até 5 s)
- **Comando / efeito observável:** (status verificável na **onda 2**; a parte do painel, na **onda 4**)
  ```
  EC=$(novo_evento 5 100.00 "Cartoes X05")
  T=$(compra_api $EC 4000000000000001)
  espera_status $T confirmed 6 >/dev/null
  # O teto NÃO se mede pelo relógio de quem sonda: `espera_status` dorme entre consultas, então o
  # instante OBSERVADO chega depois da transição real e uma confirmação dentro do teto apareceria
  # fora dele. O número que X05 cobra é o intervalo que o PRODUTO registrou — os dois `now()` do
  # mesmo relógio (o do banco), do nascimento do ingresso até o registro da resposta do gateway:
  psql_catraca "select round(extract(epoch from (resposta_do_gateway_em - criado_em)) * 1000) from ingressos where id='$T';"   # ≤ 5000
  echo $(status_ticket $T)                                     # confirmed
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select count(*) from ingressos where evento_id='$EC' and status='confirmed';"   # 1
  # (painel — onda 4, F8): curl -s -b /tmp/catraca-f3-orgA.txt "$WEB/organizador/eventos/$EC" | grep -i 'confirmados'
  ```
- **Esperado:** com o final `0001`, o ingresso **transiciona** de `pending` para `confirmed` e a
  contagem de confirmados do evento vira `1` (o número do painel é verificado na onda 4). O número que X05 cobra — **até 5 000 ms**,
  medidos da criação do ingresso (`criado_em`) ao registro da resposta do gateway
  (`resposta_do_gateway_em`), os dois do relógio do banco — é ele que tem de ser conferido: esperar até
  virar, com teto folgado, provaria a transição e deixaria passar um produto que só confirmasse no sexto
  segundo. A medição pelos instantes do banco, e não pelo relógio da sondagem, é deliberada: sondando, o
  mesmo ingresso já apareceu em 5 638 ms **dentro** do teto, porque o instante observado chega depois da
  transição. Fora do intervalo fica a autenticação e a validação do POST, que rodam antes de a transação
  abrir — milissegundos de leitura de sessão e de formulário. A faixa de 2–5 s é o atraso **sorteado** do gateway, e o teto dele é
  sorteado até 4,5 s para a volta do callback caber dentro do mesmo limite de 5 s (ver
  `gateway/gateway/regras.py`, `MARGEM_DO_CALLBACK`). Depende de F4 (onda 2). (R08, R12)
- **Evidência a arquivar:** o status, o tempo gasto em ms e a contagem.

### X13 — E13 F3→F7 (resposta tardia de `0004` não tira o `cancelled`)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  EC=$(novo_evento 5 10.00 "Cartoes X13"); T=$(compra_api $EC 4000000000000004)  # recusa, mas lenta
  curl -s -b /tmp/catraca-f3-orgA.txt -X POST "$WEB/organizador/eventos/$EC/cancelar" -o /dev/null         # < 30 s
  sleep 45
  status_ticket $T                                                                  # cancelled
  # a resposta do gateway chegou DE FATO, depois do cancelamento — e foi entregue ao produto:
  ref=$(docker compose exec -T db psql -U catraca -d catraca -tAc "select referencia_pagamento from ingressos where id='$T'")
  curl -s "$GW/cobrancas" | jq -c --arg r "$ref" '.[] | select(.referencia==$r) | {resultado, entregue, entregue_em}'   # declined, entregue:true
  ```
- **Esperado:** 45 s depois (quando o gateway responde "recusado"), o ingresso continua `cancelled`.
  O `entregue: true` é o que fecha o item: um produto que **nunca entregasse** o callback deixaria o
  ingresso `cancelled` do mesmo jeito e passaria; com ele, a prova é que a recusa tardia **chegou** e
  foi **ignorada**. Depende de F7 (onda 4). (R11)
- **Evidência a arquivar:** o status final, os instantes e o `entregue`/`entregue_em` da cobrança.

## Mapa critério → item

| Critério (PRD) | Item(ns) do contrato |
|---|---|
| F3-C1 | F3-C1 |
| F3-C2 | F3-C2 |
| F3-C3 | F3-C3 |
| F3-C4 | F3-C4 |
| F3-C5 | F3-C5 |
| F3-C6 | F3-C6 |
| F3-C7 | F3-C7 |
| F3-C8 | F3-C8 |
| X04 (E04 F4→F3) | X04 |
| X05 (E05 F3→F4) | X05 |
| X13 (E13 F3→F7) | X13 |

## Itens não verificáveis com comando

- **"Nada de PAN persistido"** (decisão 9): verifica-se por inspeção do banco (`ingressos` só tem
  `final_cartao`, nunca o número completo). Não é um critério do PRD, mas é uma decisão da spec.
- **"O resultado do gateway é decidido pela tabela de atraso"** já vem como veredito observável; o que
  não se prova por comando é a *intenção* de agendar o callback e não um `sleep` interno — inspeção do
  código do serviço `gateway` (`gateway/gateway/main.py`, `gateway/gateway/regras.py`).
- **"A referência é gerada pelo produto"**: inspeção do formato (`cob_…`) na coluna
  `referencia_pagamento`.
