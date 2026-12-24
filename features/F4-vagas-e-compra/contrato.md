# Contrato — F4 Vagas, compra na vitrine e Meus ingressos

- **Onda:** 2
- **Provê:** o inventário transacional de vagas (`compra.inventario`: `vagas_ocupadas`,
  `vagas_disponiveis`, `abrir_compra`), a vitrine com a compra do participante e "Meus ingressos".
- **Consome:** Evento e seus `status`/`preco_centavos`/`lotacao` de **F1**; sessão do participante de
  **F2**; o resultado do pagamento de **F3**.
- **Relações cobertas:** E02, E03, E04, E05, E07, E09, E12, E16, E19 (itens X02, X03, X04, X05, X07,
  X09, X12, X16, X19 abaixo).

## Pré-requisitos de ambiente

1. Subir tudo (produto + banco + gateway) com a seed:
   ```
   ./scripts/up.sh
   ```
2. Endereços e credenciais:
   ```
   WEB=http://localhost:8000
   API=http://localhost:8000
   KEY=catraca-parceiro-local                  # chave de parceiro (X-Api-Key)
   ORG_A_EMAIL=ana.organizadora@catraca.dev; ORG_A_SENHA=organizador123
   ORG_B_EMAIL=bruno.organizador@catraca.dev; ORG_B_SENHA=organizador123
   PART_EMAIL=paula.participante@catraca.dev;  PART_SENHA=participante123
   curl -s -c /tmp/catraca-f4-orgA.txt -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$ORG_A_EMAIL" --data-urlencode "senha=$ORG_A_SENHA" -o /dev/null
   curl -s -c /tmp/catraca-f4-part.txt -b /tmp/catraca-f4-part.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null
   ```
   Os arquivos de cookie (`/tmp/catraca-f4-*.txt`) são **privados desta feature de propósito**: assim
   a avaliação de F4 não colide com a de outra feature — nem com outra execução de F4 — rodando ao
   mesmo tempo na mesma máquina.
3. Helpers usados nos itens:
   ```
   psql_catraca() { docker compose exec -T db psql -U catraca -d catraca -c "$1"; }
   novo_evento() {  # $1=lotacao $2=preco $3=nome ; usa o organizador A; imprime o id
     local loc id
     loc=$(curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos" \
       --data-urlencode "nome=$3" --data-urlencode "inicio=2027-06-01T20:00" \
       --data-urlencode "local=Bar" --data-urlencode "lotacao=$1" --data-urlencode "preco=$2" \
       -o /dev/null -w '%{redirect_url}')
     id=$(echo "$loc" | grep -o 'evt_[A-Za-z0-9]*' | head -1)
     curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$id/publicar" -o /dev/null
     echo "$id"
   }
   compra_api() {  # $1=evento $2=cartao -> ticketId
     curl -s -X POST "$API/api/partner/events/$1/purchases" -H "X-Api-Key: $KEY" \
       -H 'Content-Type: application/json' \
       -d "{\"buyerEmail\":\"t@example.com\",\"cardNumber\":\"$2\"}" | jq -r .ticketId
   }
   status_ticket() { curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$1" | jq -r .status; }
   vagas_livres() {  # $1=evento
     curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -r '.[]|select(.id=="'$1'")|.availableSeats'; }
   espera_status() {  # $1=ticket $2=alvo $3=limite_s — consulta até virar (teto generoso)
     local fim=$(( $(date +%s) + $3 )) s
     while :; do
       s=$(status_ticket "$1")
       [ "$s" = "$2" ] && { echo "$s"; return 0; }
       [ "$(date +%s)" -ge "$fim" ] && { echo "$s (não virou $2 em $3 s)"; return 1; }
       sleep 0.5
     done
   }
   ```
4. Gates (fecham a feature):
   ```
   ./scripts/gates.sh
   ```

## Itens verificáveis

### F4-C1 — Compra na vitrine nasce `pending`, ocupa vaga e aparece em "Meus ingressos"
- **Comando / efeito observável:**
  ```
  E1=$(novo_evento 2 100.00 "Jazz no Porão")
  curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E1/compras" \
    --data-urlencode 'cartao=4000000000000003' -o /dev/null -w '%{http_code} %{redirect_url}\n'   # 303 /meus-ingressos
  psql_catraca "select id,codigo,status,preco_centavos from ingressos where evento_id='$E1';"
  curl -s -b /tmp/catraca-f4-part.txt "$WEB/meus-ingressos" | grep -Eo 'Jazz no Porão|Pendente|[A-Z0-9]{8}' | sort -u
  ```
- **Esperado:** compra aceita (`303` para `/meus-ingressos`, por isso `0003` — não confirma nos primeiros
  segundos); o ingresso no banco tem `status=pending`, código de 8 caracteres e a vaga ocupada; "Meus
  ingressos" mostra o nome do evento, o rótulo `Pendente` e o mesmo código. (R05, R06, R09)
- **Evidência a arquivar:** o código HTTP, a linha do banco e o trecho da página.

### F4-C2 — Pendente ocupa; recusa libera; aprovação mantém
- **Comando / efeito observável:** (o resultado do gateway é verificado na **onda 2**, com F3)
  ```
  E2=$(novo_evento 1 10.00 "Vaga Unica")
  T=$(compra_api $E2 4000000000000002)                     # recusa em 2-5 s
  sleep 6
  echo "$(status_ticket $T)"                               # declined
  psql_catraca "select count(*) from ingressos where evento_id='$E2' and status in ('pending','confirmed');"  # 0
  T2=$(compra_api $E2 4000000000000001); sleep 6; echo "$(status_ticket $T2)"   # confirmed
  psql_catraca "select count(*) from ingressos where evento_id='$E2' and status in ('pending','confirmed');"  # 1
  ```
- **Esperado:** após a recusa as vagas ocupadas voltam a `0` (a vaga libera); após a aprovação ficam `1`
  (a vaga é mantida). (R05, R06, R08)
- **Evidência a arquivar:** os dois status e as duas contagens.

### F4-C3 — Evento esgotado exibe "Ingressos esgotados" na vitrine
- **Comando / efeito observável:**
  ```
  E3=$(novo_evento 1 10.00 "Ultima Vaga")
  T=$(compra_api $E3 4000000000000001); sleep 6                        # ocupa a única vaga
  curl -s "$WEB/" | grep -c 'Ingressos esgotados'                      # ≥1
  curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E3/compras" \
    --data-urlencode 'cartao=4000000000000001' -o /dev/null -w '%{http_code}\n'   # 409
  ```
- **Esperado:** a vitrine traz `Ingressos esgotados` para o evento lotado e a tentativa de compra recebe
  `409`. (R07)
- **Evidência a arquivar:** a contagem e o código HTTP.

### F4-C4 — 30 compras simultâneas num evento de lotação 5: exatamente 5 sucessos e 25 recusas
- **Comando / efeito observável:** (prova da **onda 2** — rajada no serviço de inventário; a repetição
  pela API com códigos `202`/`409` é o item X07/F5, onda 3)
  ```
  docker compose --profile testes run --rm testes pytest -q /testes/test_concorrencia.py
                                           # 3 rodadas, cada uma num evento novo de lotação 5:
                                           # 30 compras concorrentes -> 5 sucessos e 25 recusas (sold_out),
                                           # e o banco nunca passa de 5 ocupadas
  # versão manual da rajada, pela API (onda 3):
  E4=$(novo_evento 5 10.00 "Carga")
  seq 30 | xargs -P 30 -I{} curl -s -o /dev/null -w "%{http_code}\n" \
    -X POST "$API/api/partner/events/$E4/purchases" -H "X-Api-Key: $KEY" \
    -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"carga{}@example.com","cardNumber":"4000000000000001"}' | sort | uniq -c
  psql_catraca "select count(*) from ingressos where evento_id='$E4' and status in ('pending','confirmed');"  # 5
  ```
- **Esperado:** a rajada produz exatamente `5` respostas `202` e `25` respostas `409` (a contagem no
  banco fica `5`); repetida em evento novo, o mesmo resultado. As vagas ocupadas nunca passam da lotação.
  (R05, R07)
- **Evidência a arquivar:** a saída do `uniq -c` (5×202, 25×409), a contagem no banco e o relatório do
  pytest (3 rodadas verdes).

### F4-C5 — Evento cancelado tem `vagas_disponiveis = 0`
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  E5=$(novo_evento 5 10.00 "Vai Cancelar")
  curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$E5/cancelar" -o /dev/null
  psql_catraca "select status from eventos where id='$E5';"                 # cancelled
  # `vagas_disponiveis` é DERIVADA (R05): cancelado → 0, sem olhar a lotação. Aqui chamamos a
  # MESMA função do produto em vez de recriar a conta em SQL — uma conta `lotação − ocupadas`
  # escrita à mão esquece a regra do cancelado e imprime 5, dando veredito falso.
  docker compose exec -T app python3 -c "
  from catraca.db import conexao
  from catraca.features.eventos.servico import carregar_evento
  from catraca.features.compra.inventario import vagas_disponiveis
  with conexao() as conn:
      print(vagas_disponiveis(conn, carregar_evento(conn, '$E5')))
  "                                                                          # 0
  ```
- **Esperado:** para evento `cancelled`, `vagas_disponiveis` é `0` — não a conta `lotação − ocupadas`
  (que daria `5`). Depende de F7 (onda 4). (R05, R11)
- **Evidência a arquivar:** o status e a disponibilidade `0`.

### F4-C6 — O preço gravado no ingresso é o vigente no momento da compra
- **Comando / efeito observável:**
  ```
  E6=$(novo_evento 5 100.00 "Preco Vigente")
  compra_api $E6 4000000000000001 >/dev/null                      # grava 10000
  curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$E6/editar" \
    --data-urlencode 'nome=Preco Vigente' --data-urlencode 'inicio=2027-06-01T20:00' \
    --data-urlencode 'local=Bar' --data-urlencode 'lotacao=5' --data-urlencode 'preco=150.00' -o /dev/null
  compra_api $E6 4000000000000001 >/dev/null                      # grava 15000
  psql_catraca "select preco_centavos from ingressos where evento_id='$E6' order by criado_em;"
  ```
- **Esperado:** a primeira compra grava `10000` e a segunda `15000` — a mudança de preço não reescreve a
  compra anterior. (R03)
- **Evidência a arquivar:** a lista de `preco_centavos`.

### X02 — E02 F1→F4 (publicar torna comprável com o preço/lotação cadastrados)
- **Comando / efeito observável:**
  ```
  E7=$(novo_evento 2 100.00 "Jazz X02")
  vagas_livres $E7                                                # 2
  T=$(compra_api $E7 4000000000000001)
  psql_catraca "select preco_centavos from ingressos where id='$T';"   # 10000
  ```
- **Esperado:** o evento publicado aparece com `availableSeats` = lotação e `priceCents` = cadastro; a
  primeira compra grava exatamente esse preço. (R02, R03, R06)
- **Evidência a arquivar:** `availableSeats`, o `preco_centavos` da compra.

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" só do comprador)
- **Comando / efeito observável:**
  ```
  E8=$(novo_evento 3 10.00 "Jazz X03")
  curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E8/compras" --data-urlencode 'cartao=4000000000000001' -o /dev/null
  curl -s -b /tmp/catraca-f4-part.txt "$WEB/meus-ingressos" | grep -c 'Jazz X03'                  # ≥1
  # outro participante:
  curl -s -c /tmp/catraca-f4-outro.txt -X POST "$WEB/criar-conta" \
    --data-urlencode 'nome=Zoe' --data-urlencode 'email=zoe@example.com' --data-urlencode 'senha=x1234567' -o /dev/null
  curl -s -b /tmp/catraca-f4-outro.txt "$WEB/meus-ingressos" | grep -c 'Jazz X03'                  # 0
  ```
- **Esperado:** o ingresso aparece para quem comprou e **não** para outro participante. (R09)
- **Evidência a arquivar:** as duas contagens.

### X04 — E04 F4→F3 (gateway recebe a solicitação logo após a compra)
- **Comando / efeito observável:**
  ```
  E9=$(novo_evento 5 10.00 "Jazz X04")
  T=$(compra_api $E9 4000000000000003)                            # callback lento: ainda pending
  psql_catraca "select status,referencia_pagamento from ingressos where id='$T';"
  ```
- **Esperado:** logo após a compra o ingresso está `pending` e `referencia_pagamento` **não é nulo** (o
  produto obteve a referência, provando que o gateway foi acionado). (R06)
- **Evidência a arquivar:** a linha do banco.

### X05 — E05 F3→F4 (aprovado vira `confirmed` em até 5 s e conta em Confirmados)
- **Comando / efeito observável:** (status na **onda 2**; a parte do painel, na **onda 4**)
  ```
  E10=$(novo_evento 5 100.00 "Jazz X05")
  T=$(compra_api $E10 4000000000000001)
  espera_status $T confirmed 6 >/dev/null
  # O teto NÃO se mede pelo relógio de quem sonda: `espera_status` dorme entre consultas, então o
  # instante OBSERVADO chega depois da transição real e uma confirmação dentro do teto apareceria
  # fora dele. O número que X05 cobra é o intervalo que o PRODUTO registrou — os dois `now()` do
  # mesmo relógio (o do banco), do nascimento do ingresso até o registro da resposta do gateway:
  psql_catraca "select round(extract(epoch from (resposta_do_gateway_em - criado_em)) * 1000) from ingressos where id='$T';"   # ≤ 5000
  psql_catraca "select count(*) from ingressos where evento_id='$E10' and status='confirmed';"   # 1
  # (painel — onda 4): curl -s -b /tmp/catraca-f4-orgA.txt "$WEB/organizador/eventos/$E10" | grep -i 'confirmados'
  ```
- **Esperado:** com o final `0001`, o ingresso **transiciona** de `pending` para `confirmed`, **em até
  5 000 ms medidos da compra**, e conta em Confirmados. O número cobrado é o intervalo que o produto
  registra — da criação do ingresso (`criado_em`) ao registro da resposta (`resposta_do_gateway_em`), os
  dois do relógio do banco —, e não o relógio da sondagem, que dorme entre consultas e infla o intervalo
  observado (medido assim, o mesmo ingresso já apareceu em 5 638 ms dentro do teto). Fora do intervalo
  fica a autenticação e a validação do POST, que rodam antes de a transação abrir. Esperar até virar com
  teto folgado provaria a transição, não o teto. O atraso de 2–5 s do gateway é
  sorteado com o teto em 4,5 s, para a volta do callback caber dentro do mesmo limite de 5 s (ver
  `gateway/gateway/regras.py`, `MARGEM_DO_CALLBACK`). (R08, R12)
- **Evidência a arquivar:** o status, o tempo gasto em ms e a contagem.

### X07 — E07 F4→F5 (compra pela API consome uma vaga)
- **Comando / efeito observável:** (verificável a partir da **onda 3**, depois do merge de F5)
  ```
  E11=$(novo_evento 3 10.00 "Jazz X07"); echo "antes: $(vagas_livres $E11)"        # 3
  compra_api $E11 4000000000000001 >/dev/null
  echo "depois: $(vagas_livres $E11)"                                              # 2
  ```
- **Esperado:** a listagem seguinte do mesmo evento tem `availableSeats` uma unidade menor. Depende de
  F5 (onda 3). (R05, R06)
- **Evidência a arquivar:** as duas leituras de `availableSeats`.

### X09 — E09 F4→F6 (o código de "Meus ingressos" é o que o check-in aceita; não vale em outro evento)
- **Comando / efeito observável:** (verificável a partir da **onda 3**, depois do merge de F6)
  ```
  E12=$(novo_evento 3 10.00 "Jazz X09")
  curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E12/compras" --data-urlencode 'cartao=4000000000000001' -o /dev/null
  sleep 6
  C=$(psql_catraca "select codigo from ingressos where evento_id='$E12' order by criado_em desc limit 1;" | ...)  # extraia o código
  EB=$(novo_evento 3 10.00 "Outro Evento")
  # O POST do check-in responde 303 SEM corpo: a mensagem viaja no `Location`. Um `curl` que não siga o
  # redirecionamento não imprime mensagem nenhuma — por isso o helper busca a página apontada.
  mensagem_do_checkin() { # evento  codigo -> a mensagem da página de gestão
    local destino url
    destino=$(curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$1/check-in" \
      --data-urlencode "codigo=$2" -D - -o /dev/null | sed -n 's/^[Ll]ocation: //p' | tr -d '\r')
    case "$destino" in http*) url=$destino ;; *) url="$WEB$destino" ;; esac   # o Location vem relativo
    curl -s -b /tmp/catraca-f4-orgA.txt "$url" | grep -o 'Entrada liberada\|Ingresso inválido para este evento'
  }
  mensagem_do_checkin "$E12" "$C"     # Entrada liberada
  mensagem_do_checkin "$EB" "$C"      # Ingresso inválido para este evento
  ```
- **Esperado:** o mesmo código exibido em "Meus ingressos" libera a entrada no evento dele (o `303` aponta
  para a página de gestão já com "Entrada liberada") e é recusado no check-in de outro evento ("Ingresso
  inválido para este evento"). As duas mensagens são lidas na página, não no corpo do `303`, que é vazio. Depende de F6 (onda 3). (R09, R10)
- **Evidência a arquivar:** as duas mensagens do check-in.

### X12 — E12 F4→F7 (o cancelamento transiciona exatamente os ingressos que F4 criou)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  E13=$(novo_evento 5 10.00 "Jazz X12")
  A=$(compra_api $E13 4000000000000001); sleep 6      # confirmed
  B=$(compra_api $E13 4000000000000004)               # pending (callback lento/recusa)
  D=$(compra_api $E13 4000000000000002); sleep 6      # declined
  curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$E13/cancelar" -o /dev/null
  sleep 11
  for T in $A $B $D; do echo "$T -> $(status_ticket $T)"; done   # refunded / cancelled / declined
  ```
- **Esperado:** `confirmed → refunded`, `pending → cancelled`, `declined` **não muda**. Depende de F7
  (onda 4). (R11)
- **Evidência a arquivar:** os três status.

### X16 — E16 F4→F8 (Confirmados 3 e Receita R$ 350,00 após três compras confirmadas)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F8)
  ```
  E14=$(novo_evento 5 100.00 "Jazz X16")
  for i in 1 2; do compra_api $E14 4000000000000001 >/dev/null; done     # 2 x R$ 100,00
  curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$E14/editar" \
    --data-urlencode 'nome=Jazz X16' --data-urlencode 'inicio=2027-06-01T20:00' \
    --data-urlencode 'local=Bar' --data-urlencode 'lotacao=5' --data-urlencode 'preco=150.00' -o /dev/null
  compra_api $E14 4000000000000001 >/dev/null                            # R$ 150,00 (preço novo)
  sleep 6
  curl -s -b /tmp/catraca-f4-orgA.txt "$WEB/organizador/eventos/$E14" | grep -Ei 'confirmados|receita'
  ```
- **Esperado:** o painel mostra Confirmados `3` e Receita `R$ 350,00` (100+100+150, preço vigente por
  compra). Depende de F8 (onda 4). (R03, R12)
- **Evidência a arquivar:** o trecho do painel.

### X19 — E19 F4→F1 (a contagem que F1 usa para recusar a lotação é esta)
- **Comando / efeito observável:**
  ```
  # Evento PRÓPRIO do item, criado e publicado com o helper deste contrato: o `$E10` que o X05 cria
  # tem lotação 5 e UMA compra confirmada, e este item precisa de lotação 3 com uma confirmada e UMA
  # PENDENTE — é a pendente ocupando a vaga que prova a contagem (R05). O item roda dentro da janela
  # da pendente: depois de 30–40 s ela vira `declined`, a vaga é liberada, e a lotação 1 deixaria de
  # ser menor que o ocupado.
  EX19=$(novo_evento 3 100.00 "Contagem X19")
  compra_api "$EX19" 4000000000000001 >/dev/null     # confirma em 2–5 s
  sleep 6
  compra_api "$EX19" 4000000000000004 >/dev/null     # fica pendente 30–40 s
  psql_catraca "select count(*) from ingressos where evento_id='$EX19' and status in ('pending','confirmed');"   # 2
  curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$EX19/editar" \
    --data-urlencode 'nome=Contagem X19' --data-urlencode "inicio=$MES_QUE_VEM" \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=1' --data-urlencode 'preco=100.00' -o /dev/null -w '%{http_code}\n'   # 400
  curl -s -b /tmp/catraca-f4-orgA.txt -X POST "$WEB/organizador/eventos/$EX19/editar" \
    --data-urlencode 'nome=Contagem X19' --data-urlencode "inicio=$MES_QUE_VEM" \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=100.00' -o /dev/null -w '%{http_code}\n'   # 303
  psql_catraca "select lotacao from eventos where id='$EX19';"                       # 2
  ```
- **Esperado:** `400` na lotação 1 e `303` na 2, **no evento próprio do item** — a recusa de F1 usa a **contagem** que F4 deriva
  (`vagas_ocupadas`, R05): são duas porque a `pending` ocupa. Se quem contasse fosse F1, a pendente não
  contaria e a lotação 1 passaria. É a mesma contagem que a vitrine usa para dizer `availableSeats`.
  Depende de F1 (onda 1). (R03, R05)
- **Evidência a arquivar:** os dois códigos HTTP, a contagem de ocupadas e a lotação final.

## Mapa critério → item

| Critério (PRD) | Item(ns) do contrato |
|---|---|
| F4-C1 | F4-C1 |
| F4-C2 | F4-C2 |
| F4-C3 | F4-C3 |
| F4-C4 | F4-C4 |
| F4-C5 | F4-C5 |
| F4-C6 | F4-C6 |
| X02 (E02 F1→F4) | X02 |
| X03 (E03 F2→F4) | X03 |
| X04 (E04 F4→F3) | X04 |
| X05 (E05 F3→F4) | X05 |
| X07 (E07 F4→F5) | X07 |
| X09 (E09 F4→F6) | X09 |
| X12 (E12 F4→F7) | X12 |
| X16 (E16 F4→F8) | X16 |
| X19 (E19 F4→F1) | X19 |

## Itens não verificáveis com comando

- **"A vaga é liberada no exato instante da recusa"** não tem comando direto: observa-se pela contagem
  derivada antes/depois; não existe um evento "vaga liberada" separado.
- **"Um ingresso por compra"** (R06) verifica-se por inspeção: cada `POST` cria exatamente uma linha em
  `ingressos`; não há campo de quantidade para variar.
- **"Compras da API não têm conta de participante"** prova-se por inspeção (`ingressos.comprador_usuario_id`
  nulo nas compras com `X-Api-Key`), não por comando HTTP.
- **O lock `SELECT … FOR UPDATE` na linha do evento** é a causa da garantia de F4-C4, mas o que se
  observa por comando é o **efeito** (5 sucessos / 25 recusas); a causa exige ler `inventario.py`.
