#!/usr/bin/env bash
#
# Fluxo do avaliador — os passos 1 a 16 do brief, executados de ponta a ponta contra o
# produto, com a verificação de cada resultado esperado.
#
#   WEB=http://localhost:8000 KEY=catraca-parceiro-local ./scripts/fluxo-do-avaliador.sh
#
# Se você mover alguma porta no `docker compose`, diga onde cada coisa ficou: `WEB` é o produto e
# `GW` é o gateway simulado (`http://localhost:8099` é o padrão). O gateway é lido direto em UM
# ponto — o X13, que pergunta a ele se a resposta tardia foi entregue —, e é o único item que não
# passa pelo produto: com o `GW` errado ele responde vazio e a verificação falha por endereço, não
# por comportamento.
#
# Contra um banco já usado, passe SUFIXO (ver adiante). Nos gates este script roda como
# tests/test_fluxo_do_avaliador.py, depois dos testes de feature — por isso o sufixo.
#
# Os passos 17 (gates, derrubar e subir de novo) e 18 (mapa dos artefatos) são de harness
# e estão no README. Este script cobre o produto, do jeito que o brief descreve.
#
# O script FALHA (sai com 1) se qualquer verificação não bater, e imprime o que se
# esperava e o que veio. Ele não deixa nada para trás: cria os eventos com nome próprio e
# usa cookies num diretório temporário privado.
#
set -uo pipefail

WEB=${WEB:-http://localhost:8000}
API="$WEB/api/partner"
KEY=${KEY:-catraca-parceiro-local}
# O gateway simulado. Da máquina do avaliador é `localhost:8099`; de dentro da rede do
# compose (quando este script roda como teste) é `gateway:8099`.
GW=${GW:-http://localhost:8099}

# Os eventos levam o nome do brief. Contra um banco já usado (a suíte roda antes deste
# script nos gates, e os testes criam eventos próprios), passe um sufixo — SUFIXO=abc —
# para que o passo 2 não encontre um evento homônimo deixado por outra execução.
SUFIXO=${SUFIXO:-}
NOME_E1="E1 - Jazz no Porão$SUFIXO"
NOME_E2="E2 - Roda de Conversa$SUFIXO"
NOME_E3="E3 - Workshop$SUFIXO"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
JAR_A="$TMP/orgA.txt"
JAR_B="$TMP/orgB.txt"
JAR_P="$TMP/participante.txt"
JAR_NOVO="$TMP/novo.txt"
CORPO="$TMP/corpo"
CABECALHOS="$TMP/cabecalhos"

falhas=0
passos=0

# ------------------------------------------------------------------ utilidades

titulo() { printf '\n\033[1m=== %s\033[0m\n' "$*"; }
nota() { printf '    %s\n' "$*"; }

verificar() { # rótulo  esperado  obtido
  passos=$((passos + 1))
  if [ "$2" = "$3" ]; then
    printf '    [ok]    %s: %s\n' "$1" "$3"
  else
    printf '    [FALHA] %s: esperado "%s", veio "%s"\n' "$1" "$2" "$3"
    falhas=$((falhas + 1))
  fi
}

# O `[[ "$3" == *"$2"* ]]` é de propósito: `printf ... | grep -q` sob `set -o pipefail`
# devolve 141 quando a agulha aparece antes do fim de uma página grande — o `grep -q` sai
# cedo, o `printf` leva SIGPIPE ao continuar escrevendo, e o pipeline inteiro conta como
# falha. Era assim que a vitrine de 155 KB "não continha" um rótulo que estava nela.
verificar_contem() { # rótulo  agulha  texto
  passos=$((passos + 1))
  if [[ "$3" == *"$2"* ]]; then
    printf '    [ok]    %s: contém "%s"\n' "$1" "$2"
  else
    printf '    [FALHA] %s: NÃO contém "%s" (%s bytes de resposta)\n' "$1" "$2" "${#3}"
    falhas=$((falhas + 1))
  fi
}

verificar_nao_contem() { # rótulo  agulha  texto
  passos=$((passos + 1))
  if [[ "$3" == *"$2"* ]]; then
    printf '    [FALHA] %s: NÃO deveria conter "%s"\n' "$1" "$2"
    falhas=$((falhas + 1))
  else
    printf '    [ok]    %s: não contém "%s"\n' "$1" "$2"
  fi
}

com_web() { # jar  curl-args...   (guarda o corpo em $CORPO e os cabeçalhos em $CABECALHOS)
  local jar=$1
  shift
  curl -s -b "$jar" -c "$jar" -D "$CABECALHOS" -o "$CORPO" "$@"
}

com_web_status() { # jar  curl-args...
  com_web "$@"
  printf '%s' "$(grep -m1 '^HTTP/' "$CABECALHOS" | awk '{print $2}')"
}

localizacao() { grep -i '^location:' "$CABECALHOS" | tr -d '\r' | sed 's/^[Ll]ocation: //'; }

entrar() { # jar  e-mail  senha
  rm -f "$1"
  curl -s -c "$1" -o /dev/null -d "email=$2&senha=$3" "$WEB/entrar"
}

api() { curl -s -H "X-Api-Key: $KEY" "$@"; }

api_post() { # evento  cartao  e-mail  -> status no stdout, corpo em $CORPO
  curl -s -o "$CORPO" -w '%{http_code}' -X POST "$API/events/$1/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d "{\"buyerEmail\":\"$3\",\"cardNumber\":\"$2\"}"
}

ticket_id() {
  local id
  id=$(grep -o '"ticketId":"[^"]*"' "$CORPO" | head -1 | cut -d'"' -f4)
  if [ -z "$id" ]; then
    printf '    [FALHA] a resposta não trouxe ticketId: %s\n' "$(head -c 200 "$CORPO")" >&2
    falhas=$((falhas + 1))
  fi
  printf '%s' "$id"
}

campo() { grep -o "\"$1\":\"[^\"]*\"" "$CORPO" | head -1 | cut -d'"' -f4; }

status_do_ingresso() { api "$API/tickets/$1" | grep -o '"status":"[^"]*"' | head -1 | cut -d'"' -f4; }

esperar_status() { # ticket  alvo  segundos
  local limite=$((SECONDS + $3)) atual
  while [ $SECONDS -lt $limite ]; do
    atual=$(status_do_ingresso "$1")
    [ "$atual" = "$2" ] && break
    sleep 1
  done
  printf '%s' "$atual"
}

# Um relógio de parede em milissegundos não é mais necessário: o teto de X05 é medido pelos
# instantes do banco (abaixo). O que sobra é limite de paciência da sondagem, e para isso o
# segundo cheio basta — `date +%s` existe em qualquer lugar, ao contrário do `%N`, que é
# extensão do GNU date e não existe no macOS (que o brief admite).
agora_ms() { printf '%s' "$(( $(date +%s) * 1000 ))"; }

# `date -d` também é extensão do GNU date. A conta de datas sai do python3, que este script
# já usa para ler o JSON do gateway — nenhuma dependência nova.
data_daqui_a() { # dias (negativo para o passado)
  python3 -c 'import datetime as d, sys; print((d.date.today() + d.timedelta(days=int(sys.argv[1]))).isoformat() + "T20:00")' "$1"
}

# O teto de 5 s de X05/R08 medido pelos instantes que o PRODUTO persistiu — os dois
# `now()` do MESMO relógio (o do banco), do nascimento do ingresso (o POST da compra) até
# a resposta do gateway ser registrada: `resposta_do_gateway_em - criado_em`.
#
# Medir pela sondagem não serve: `esperar_status` dorme entre consultas, então o instante
# OBSERVADO chega DEPOIS da transição real, e uma confirmação dentro do teto aparece fora
# dele — o critério reprovaria por atraso de observação, não do produto. Foi o que a
# segunda passagem independente viu: 5 638 ms observados, com o produto dentro do teto.
#
# Dois caminhos, um por contexto, os dois lendo o MESMO delta: de dentro da rede do compose
# (quando este script roda como teste) há psycopg e `DATABASE_URL`, mas não há `docker`; na
# máquina do avaliador é o contrário. Devolve -1 se o produto ainda não registrou a resposta.
# Consulta ao banco do produto pelo caminho que existe em cada contexto, e devolve a
# primeira coluna da primeira linha sem espaços (vazio quando não há linha).
consulta_ao_banco() { # sql
  local saida
  if python3 -c 'import psycopg' 2>/dev/null; then
    saida=$(SQL="$1" python3 -c '
import os, psycopg
with psycopg.connect(os.environ["DATABASE_URL"]) as cx:
    linha = cx.execute(os.environ["SQL"]).fetchone()
print(linha[0] if linha else "")
' 2>/dev/null)
  else
    saida=$(SQL="$1" docker compose -p "${COMPOSE_PROJECT_NAME:-catraca}" exec -T -e SQL db \
      sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "$SQL"' 2>/dev/null)
  fi
  printf '%s' "$(printf '%s' "$saida" | tr -d '[:space:]')"
}

# O que este delta NÃO inclui, dito com clareza: a autenticação e a validação do POST (a
# guarda de participante e a checagem do cartão, em `compra/rotas.py`) acontecem ANTES de a
# transação abrir, e `criado_em` nasce com o INSERT. São milissegundos de leitura de sessão e
# de formulário — mas o tempo percebido por quem compra é um pouco maior que o delta.
latencia_da_confirmacao_ms() { # ingresso (id ou código)
  local n
  n=$(consulta_ao_banco "select coalesce(round(extract(epoch from (resposta_do_gateway_em - criado_em)) * 1000)::text, '-1') from ingressos where id = '$1' or codigo = '$1';")
  printf '%s' "${n:--1}"
}

# A referência de cobrança daquele ingresso: é ela que liga o ingresso à cobrança do gateway,
# e é por ela que o X13 confere a entrega (ver `entregue_do_gateway`).
referencia_do_ingresso() { # ingresso (id ou código)
  consulta_ao_banco "select coalesce(referencia_pagamento, '-') from ingressos where id = '$1' or codigo = '$1';"
}

# Devolve "status gasto_ms" e NÃO chama `verificar`: isto é sempre usado dentro de `$( )`,
# e um `verificar` ali dentro contaria no subshell — os contadores do relatório se
# perderiam. Quem verifica é `verificar_confirmacao`, no shell de fora. A sondagem decide
# SE confirmou; o TEMPO vem de `latencia_da_confirmacao_ms`.
confirmar_em_ate_5s() { # ingresso
  printf '%s %s' "$(esperar_status "$1" confirmed 20)" "$(latencia_da_confirmacao_ms "$1")"
}

# O mesmo critério, pela vitrine: espera o "Confirmado" aparecer em Meus ingressos. O
# tempo, aqui também, vem dos instantes persistidos — o `$2` é o CÓDIGO do ingresso, que é o
# que a página mostra; a sondagem só decide SE a tela já diz "Confirmado".
confirmar_na_vitrine_em_ate_5s() { # jar  codigo_do_ingresso
  local html="" inicio
  inicio=$(agora_ms)
  while [ "$(( $(agora_ms) - inicio ))" -lt 20000 ]; do
    html=$(curl -s -b "$1" "$WEB/meus-ingressos")
    [[ "$html" == *"Confirmado"* ]] && break
    sleep 0.1
  done
  if [[ "$html" == *"Confirmado"* ]]; then
    printf 'confirmed %s' "$(latencia_da_confirmacao_ms "$2")"
  else
    printf 'pending -1'
  fi
}

verificar_confirmacao() { # rótulo  "status gasto_ms"
  local gasto=${2##* }
  verificar "$1: status" "confirmed" "${2%% *}"
  if [ "$gasto" = "-1" ]; then
    verificar "$1: o produto registrou a resposta do gateway" "sim" "não"
  elif [ "$gasto" -le 5000 ]; then
    verificar "$1: confirmado em até 5 s (gastou ${gasto} ms no banco)" "dentro" "dentro"
  else
    verificar "$1: confirmado em até 5 s (gastou ${gasto} ms no banco)" "dentro" "fora dos 5 s"
  fi
}

# O `entregue` do gateway: prova que a resposta tardia CHEGOU ao produto, e não só que o
# ingresso continuou cancelado. Sem ele, um produto que nunca entregasse o callback passaria
# no item X13 — deixaria o ingresso cancelado do mesmo jeito.
# A busca é pela REFERÊNCIA da cobrança daquele ingresso, não pelo final do cartão: o
# gateway devolve a lista da mais recente para a mais antiga, então filtrar só pelo `0003` e
# pegar a última pegaria a cobrança de um rerun anterior — já entregue — e o X13 passaria sem
# provar nada sobre a compra T5 de agora. Sem referência ou sem cobrança, devolve "nenhuma
# cobranca" e a verificação falha.
entregue_do_gateway() { # referencia
  curl -s "$GW/cobrancas" | python3 -c '
import json, sys
alvo = sys.argv[1]
cobrancas = [c for c in json.load(sys.stdin) if c.get("referencia") == alvo]
print(str(cobrancas[0]["entregue"]).lower() if cobrancas else "nenhuma cobranca")
' "$1"
}

painel() { # html  chave
  printf '%s' "$1" | grep -o "data-painel=\"$2\">[^<]*" | sed 's/.*>//'
}

criar_evento() { # jar  nome  inicio  local  lotacao  preco  -> id no stdout
  com_web "$1" -X POST "$WEB/organizador/eventos" \
    --data-urlencode "nome=$2" --data-urlencode "inicio=$3" \
    --data-urlencode "local=$4" --data-urlencode "lotacao=$5" \
    --data-urlencode "preco=$6"
  # O Location vem com `?recado=...`: a query não faz parte do id.
  localizacao | sed 's#.*/organizador/eventos/##; s/?.*//'
}

exigir_id() { # rótulo  id
  case "$2" in
    evt_*|tkt_*) printf '%s' "$2" ;;
    *)
      printf '    [FALHA] %s: não veio um id válido ("%s")\n' "$1" "$2"
      falhas=$((falhas + 1))
      printf '%s' "$2"
      ;;
  esac
}

publicar() { # jar  evento  -> status no stdout
  com_web "$1" -X POST "$WEB/organizador/eventos/$2/publicar"
  printf '%s' "$(grep -m1 '^HTTP/' "$CABECALHOS" | awk '{print $2}')"
}

editar() { # jar  evento  nome  inicio  local  lotacao  preco  -> status no stdout
  com_web "$1" -X POST "$WEB/organizador/eventos/$2/editar" \
    --data-urlencode "nome=$3" --data-urlencode "inicio=$4" \
    --data-urlencode "local=$5" --data-urlencode "lotacao=$6" --data-urlencode "preco=$7"
  printf '%s' "$(grep -m1 '^HTTP/' "$CABECALHOS" | awk '{print $2}')"
}

checkin() { # evento  codigo  -> a página de gestão já com a mensagem
  if [ -z "$2" ]; then
    printf '    [FALHA] check-in sem código (o código anterior não foi obtido)\n' >&2
    falhas=$((falhas + 1))
    return
  fi
  com_web "$JAR_A" -X POST "$WEB/organizador/eventos/$1/check-in" --data-urlencode "codigo=$2"
  local destino url
  destino=$(localizacao)
  # O Location vem relativo (`/organizador/...`): sem o esquema e o host o curl não sabe
  # para onde ir.
  case "$destino" in
    http*) url=$destino ;;
    *) url="$WEB$destino" ;;
  esac
  curl -s -b "$JAR_A" "$url"
}

gestao() { curl -s -b "$1" "$WEB/organizador/eventos/$2"; }

objeto_na_listagem() { # evento  json
  printf '%s' "$2" | tr '}' '\n' | grep -F "\"id\":\"$1\"" | head -1
}

available_seats() { objeto_na_listagem "$1" "$2" | grep -o '"availableSeats":[0-9]*' | cut -d: -f2; }

# ------------------------------------------------------------------ passo 1

titulo "Passo 1 — o produto responde em \$WEB, com a seed carregada"
verificar "GET /saude" "200" \
  "$(curl -s -o /dev/null -w '%{http_code}' "$WEB/saude")"
verificar "a vitrine responde" "200" "$(curl -s -o /dev/null -w '%{http_code}' "$WEB/")"

# ------------------------------------------------------------------ passo 2

titulo "Passo 2 — A cria E1 (lotação 2, R\$ 100,00) sem publicar; fica fora da vitrine e da API"
entrar "$JAR_A" ana.organizadora@catraca.dev organizador123
MES_QUE_VEM=$(data_daqui_a 31)
E1=$(criar_evento "$JAR_A" "$NOME_E1" "$MES_QUE_VEM" "Bar do Zé" 2 "100,00")
nota "E1 = $E1"
verificar_contem "E1 nasce em rascunho" "Rascunho" "$(gestao "$JAR_A" "$E1")"
verificar_nao_contem "a vitrine deslogada não mostra E1" "$NOME_E1" "$(curl -s "$WEB/")"
verificar_nao_contem "a listagem da API não mostra E1" "$E1" "$(api "$API/events")"

# ------------------------------------------------------------------ passo 3

titulo "Passo 3 — criar evento com a data de ontem é rejeitado"
ONTEM=$(data_daqui_a -1)
status=$(com_web_status "$JAR_A" -X POST "$WEB/organizador/eventos" \
  --data-urlencode "nome=Evento do Passado" --data-urlencode "inicio=$ONTEM" \
  --data-urlencode "local=Bar" --data-urlencode "lotacao=10" --data-urlencode "preco=10,00")
verificar "criação com data no passado" "400" "$status"
verificar_nao_contem "o evento do passado não foi criado" "Evento do Passado" \
  "$(curl -s -b "$JAR_A" "$WEB/organizador/eventos")"

# ------------------------------------------------------------------ passo 4

titulo "Passo 4 — publicar E1: aparece na vitrine e na API com availableSeats 2 e priceCents 10000"
verificar "publicar" "303" "$(publicar "$JAR_A" "$E1")"
verificar_contem "a vitrine mostra E1" "$NOME_E1" "$(curl -s "$WEB/")"
LISTA=$(api "$API/events")
verificar "availableSeats" "2" "$(available_seats "$E1" "$LISTA")"
verificar "priceCents" "10000" \
  "$(objeto_na_listagem "$E1" "$LISTA" | grep -o '"priceCents":[0-9]*' | cut -d: -f2)"

# ------------------------------------------------------------------ passo 5

titulo "Passo 5 — participante novo compra E1 na vitrine com o cartão 4000000000000001"
EMAIL_NOVO="avaliador-$(date +%s)@example.com"
curl -s -c "$JAR_NOVO" -o /dev/null -X POST "$WEB/criar-conta" \
  --data-urlencode "nome=Avaliador" --data-urlencode "email=$EMAIL_NOVO" \
  --data-urlencode "senha=senha12345"
status=$(com_web_status "$JAR_NOVO" -X POST "$WEB/eventos/$E1/compras" \
  --data-urlencode "cartao=4000000000000001")
verificar "compra na vitrine" "303" "$status"
MEUS=$(curl -s -b "$JAR_NOVO" "$WEB/meus-ingressos")
C1=$(printf '%s' "$MEUS" | grep -o 'class="codigo">[A-Z0-9]*' | head -1 | sed 's/.*>//')
nota "C1 = $C1"
verificar_contem "o ingresso aparece em Meus ingressos" "$NOME_E1" "$MEUS"
verificar_contem "com o status Pendente" "Pendente" "$MEUS"
# X05/R08 medidos: o tempo vem dos instantes que o produto persistiu na compra acima.
verificar_confirmacao "C1 (vitrine)" "$(confirmar_na_vitrine_em_ate_5s "$JAR_NOVO" "$C1")"

# ------------------------------------------------------------------ passo 6

titulo "Passo 6 — compra de E1 pela API com o cartão 4000000000000004 (recusa lenta)"
verificar "resposta da compra" "202" "$(api_post "$E1" 4000000000000004 t2@example.com)"
T2=$(ticket_id)
verificar "a resposta traz status pending" "pending" "$(campo status)"
verificar "T2 ocupa vaga: availableSeats" "0" "$(available_seats "$E1" "$(api "$API/events")")"
nota "T2 = $T2"
INICIO_T2=$SECONDS

# ------------------------------------------------------------------ passo 7

titulo "Passo 7 — sem vaga: a API responde 409 sold_out e a vitrine diz Ingressos esgotados"
verificar "compra sem vaga pela API" "409" "$(api_post "$E1" 4000000000000001 t3@example.com)"
verificar "código de erro" "sold_out" "$(campo error)"
verificar_contem "a vitrine do participante" "Ingressos esgotados" \
  "$(curl -s -b "$JAR_NOVO" "$WEB/")"

# ------------------------------------------------------------------ passo 8

titulo "Passo 8 — a recusa tardia libera a vaga"
nota "esperando 45 s desde a compra de T2 (o 0004 responde entre 30 e 40 s)..."
while [ $((SECONDS - INICIO_T2)) -lt 45 ]; do sleep 3; done
verificar "T2 depois da resposta do gateway" "declined" "$(status_do_ingresso "$T2")"
verificar "availableSeats volta a 1" "1" "$(available_seats "$E1" "$(api "$API/events")")"
verificar "compra com o cartão 0001 (T3)" "202" "$(api_post "$E1" 4000000000000001 t4@example.com)"
T3=$(ticket_id)
verificar_confirmacao "T3" "$(confirmar_em_ate_5s "$T3")"

# ------------------------------------------------------------------ passo 9

titulo "Passo 9 — reduzir a lotação abaixo do ocupado é rejeitado; aumentar é aceito"
verificar "reduzir a lotação de E1 para 1" "400" \
  "$(editar "$JAR_A" "$E1" "$NOME_E1" "$MES_QUE_VEM" "Bar do Zé" 1 "100,00")"
verificar "mudar o preço para 150 e a lotação para 3" "303" \
  "$(editar "$JAR_A" "$E1" "$NOME_E1" "$MES_QUE_VEM" "Bar do Zé" 3 "150,00")"
verificar "compra com o cartão 0001 (T4)" "202" "$(api_post "$E1" 4000000000000001 t5@example.com)"
T4=$(ticket_id)
verificar_confirmacao "T4" "$(confirmar_em_ate_5s "$T4")"
P9=$(gestao "$JAR_A" "$E1")
verificar "painel Confirmados" "3" "$(painel "$P9" confirmados)"
verificar "painel Pendentes" "0" "$(painel "$P9" pendentes)"
verificar "painel Check-ins" "0" "$(painel "$P9" check-ins)"
verificar "painel Vagas disponíveis" "0" "$(painel "$P9" vagas-disponiveis)"
verificar "painel Receita" 'R$ 350,00' "$(painel "$P9" receita)"
verificar "painel Estornados" "0" "$(painel "$P9" estornados)"

# ------------------------------------------------------------------ passo 10

titulo "Passo 10 — o check-in de E1: as quatro mensagens"
verificar_contem "C1 → Entrada liberada" "Entrada liberada" "$(checkin "$E1" "$C1")"
verificar_contem "C1 de novo → Ingresso já utilizado" "Ingresso já utilizado" "$(checkin "$E1" "$C1")"
verificar_contem "um código pendente → Ingresso não confirmado" "Ingresso não confirmado" \
  "$(checkin "$E1" "$(api "$API/tickets/$T2" | grep -o '"code":"[^"]*"' | cut -d'"' -f4)")"
verificar_contem "um código inexistente → Ingresso inválido para este evento" \
  "Ingresso inválido para este evento" "$(checkin "$E1" "ZZZZZZZZ")"
verificar "painel Check-ins depois do check-in" "1" "$(painel "$(gestao "$JAR_A" "$E1")" check-ins)"
ENDERECO="$WEB/organizador/eventos/$E1"
nota "endereço da página de gestão de E1: $ENDERECO"

# ------------------------------------------------------------------ passo 11

titulo "Passo 11 — B não vê nada de E1, nem pela lista nem pelo endereço direto"
entrar "$JAR_B" bruno.organizador@catraca.dev organizador123
verificar_nao_contem "a lista de B não mostra E1" "$NOME_E1" \
  "$(curl -s -b "$JAR_B" "$WEB/organizador/eventos")"
verificar "B no endereço direto de E1" "404" "$(com_web_status "$JAR_B" "$ENDERECO")"
verificar_nao_contem "e a resposta não vaza o nome de E1" "$NOME_E1" "$(cat "$CORPO")"
MES_QUE_VEM_B=$(data_daqui_a 62)
E2=$(criar_evento "$JAR_B" "$NOME_E2" "$MES_QUE_VEM_B" "Sala 2" 1 "20,00")
publicar "$JAR_B" "$E2" >/dev/null
verificar "compra de E2 pela API (C3)" "202" "$(api_post "$E2" 4000000000000001 c3@example.com)"
T_C3=$(ticket_id)
verificar_confirmacao "C3" "$(confirmar_em_ate_5s "$T_C3")"
C3=$(api "$API/tickets/$T_C3" | grep -o '"code":"[^"]*"' | cut -d'"' -f4)
nota "E2 = $E2, C3 = $C3"
verificar_contem "C3 no check-in de E1 → Ingresso inválido para este evento" \
  "Ingresso inválido para este evento" "$(checkin "$E1" "$C3")"
entrar "$JAR_P" paula.participante@catraca.dev participante123
verificar "o participante da seed no endereço de E1" "403" "$(com_web_status "$JAR_P" "$ENDERECO")"
verificar_nao_contem "e a resposta não vaza o nome de E1" "$NOME_E1" "$(cat "$CORPO")"
verificar "deslogado no endereço de E1" "303" "$(com_web_status "$TMP/vazio.txt" "$ENDERECO")"

# ------------------------------------------------------------------ passo 12

titulo "Passo 12 — E3: uma compra lenta (0003) e uma rápida (0001), e o cancelamento no meio"
E3=$(criar_evento "$JAR_A" "$NOME_E3" "$MES_QUE_VEM" "Sala 3" 5 "50,00")
publicar "$JAR_A" "$E3" >/dev/null
# A ORDEM aqui é o que torna o passo determinístico. O que ele exige é que o cancelamento aconteça
# ANTES da resposta do cartão 0003 — que chega em 30–40 s no modo normal e em 3–4 s no modo rápido
# (`GATEWAY_SPEED=rapido` divide o atraso por 10, ADR 0005). Por isso a compra do cartão RÁPIDO
# (0001) vem primeiro, com a espera da confirmação dela, e só depois a do lento, seguida do
# cancelamento: assim o intervalo entre a compra lenta e o cancelamento é de uma requisição, e não
# do tempo que a máquina levar para confirmar o outro ingresso — sob carga, esse tempo pode passar
# dos 3 s do modo rápido e o cancelamento perderia a corrida (que é o que o gate viu acontecer).
verificar "compra com o cartão 0001 (T6)" "202" "$(api_post "$E3" 4000000000000001 t6@example.com)"
T6=$(ticket_id)
verificar_confirmacao "T6" "$(confirmar_em_ate_5s "$T6")"
C6=$(api "$API/tickets/$T6" | grep -o '"code":"[^"]*"' | cut -d'"' -f4)
verificar "compra com o cartão 0003 (T5)" "202" "$(api_post "$E3" 4000000000000003 t5@example.com)"
T5=$(ticket_id)
INICIO_T5=$SECONDS
nota "E3 = $E3, T5 = $T5, T6 = $T6, C6 = $C6"
nota "cancelando E3 aos $((SECONDS - INICIO_T5)) s da compra de T5 (o 0003 responde entre 30 e 40 s, ou 2–4 s no modo rápido)"
verificar "cancelar E3" "303" \
  "$(com_web_status "$JAR_A" -X POST "$WEB/organizador/eventos/$E3/cancelar")"

# ------------------------------------------------------------------ passo 13

titulo "Passo 13 — E3 sai da vitrine e da API, e os ingressos mudam em até 10 s"
verificar_nao_contem "a vitrine não mostra E3" "$NOME_E3" "$(curl -s "$WEB/")"
verificar_nao_contem "a listagem da API não mostra E3" "$E3" "$(api "$API/events")"
verificar "compra de E3 pela API" "404" "$(api_post "$E3" 4000000000000001 t7@example.com)"
verificar "código de erro" "event_not_available" "$(campo error)"
verificar "T6 fica estornado" "refunded" "$(esperar_status "$T6" refunded 10)"
verificar "T5 fica cancelado" "cancelled" "$(esperar_status "$T5" cancelled 10)"
verificar_nao_contem "a página de E3 não oferece editar" "/editar" "$(gestao "$JAR_A" "$E3")"

# ------------------------------------------------------------------ passo 14

titulo "Passo 14 — a resposta tardia do gateway não ressuscita T5"
nota "esperando 45 s desde a compra de T5..."
while [ $((SECONDS - INICIO_T5)) -lt 45 ]; do sleep 3; done
verificar "T5 continua cancelado" "cancelled" "$(status_do_ingresso "$T5")"
REF_T5=$(referencia_do_ingresso "$T5")
nota "referência da cobrança de T5: $REF_T5"
verificar "a resposta tardia do 0003 foi entregue ao produto" "true" "$(entregue_do_gateway "$REF_T5")"
P14=$(gestao "$JAR_A" "$E3")
verificar_contem "a página de gestão de E3 diz Evento cancelado" "Evento cancelado" "$P14"
verificar "painel de E3 Confirmados" "0" "$(painel "$P14" confirmados)"
verificar "painel de E3 Pendentes" "0" "$(painel "$P14" pendentes)"
verificar "painel de E3 Check-ins" "0" "$(painel "$P14" check-ins)"
verificar "painel de E3 Vagas disponíveis" "0" "$(painel "$P14" vagas-disponiveis)"
verificar "painel de E3 Receita" 'R$ 0,00' "$(painel "$P14" receita)"
verificar "painel de E3 Estornados" "1" "$(painel "$P14" estornados)"
verificar_contem "C6 no check-in de E3 → Evento cancelado" "Evento cancelado" "$(checkin "$E3" "$C6")"

# ------------------------------------------------------------------ passo 15

titulo "Passo 15 — a rajada: 30 compras simultâneas em lotação 5, em dois eventos novos"
rajada() { # evento -> "5 202 25 409"
  seq 30 | xargs -P 30 -I{} curl -s -o /dev/null -w "%{http_code}\n" \
    -X POST "$API/events/$1/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"carga{}@example.com","cardNumber":"4000000000000001"}' \
    | sort | uniq -c | awk '{printf "%s %s ", $1, $2}'
}
for n in 4 5; do
  E=$(criar_evento "$JAR_A" "E$n - Rajada" "$MES_QUE_VEM" "Pátio" 5 "10,00")
  publicar "$JAR_A" "$E" >/dev/null
  SAIDA=$(rajada "$E")
  nota "E$n = $E → $SAIDA"
  verificar "E$n: respostas 202" "5" "$(printf '%s' "$SAIDA" | awk '{for(i=1;i<=NF;i+=2) if($(i+1)==202) print $i}')"
  verificar "E$n: respostas 409" "25" "$(printf '%s' "$SAIDA" | awk '{for(i=1;i<=NF;i+=2) if($(i+1)==409) print $i}')"
  sleep 10
  PG=$(gestao "$JAR_A" "$E")
  verificar "E$n: painel Confirmados" "5" "$(painel "$PG" confirmados)"
  verificar "E$n: painel Vagas disponíveis" "0" "$(painel "$PG" vagas-disponiveis)"
done

# ------------------------------------------------------------------ passo 16

titulo "Passo 16 — o contrato fixo da API de parceiros"
verificar "GET /events sem chave" "401" \
  "$(curl -s -o "$CORPO" -w '%{http_code}' "$API/events")"
verificar "código de erro" "unauthorized" "$(campo error)"
verificar "GET /events com chave errada" "401" \
  "$(curl -s -o "$CORPO" -w '%{http_code}' -H 'X-Api-Key: chave-errada' "$API/events")"
verificar "POST /purchases sem chave" "401" \
  "$(curl -s -o "$CORPO" -w '%{http_code}' -X POST "$API/events/$E1/purchases" \
    -H 'Content-Type: application/json' -d '{"buyerEmail":"x@example.com","cardNumber":"4000000000000001"}')"
verificar "GET /tickets sem chave" "401" \
  "$(curl -s -o "$CORPO" -w '%{http_code}' "$API/tickets/$T3")"
verificar "compra com cartão de 3 dígitos" "422" \
  "$(curl -s -o "$CORPO" -w '%{http_code}' -X POST "$API/events/$E1/purchases" \
    -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x@example.com","cardNumber":"123"}')"
verificar "código de erro" "invalid_request" "$(campo error)"
verificar "consulta de ingresso inexistente" "404" \
  "$(curl -s -o "$CORPO" -w '%{http_code}' -H "X-Api-Key: $KEY" "$API/tickets/tkt_inexistente")"
verificar "código de erro" "ticket_not_found" "$(campo error)"

# ------------------------------------------------------------------ resumo

titulo "Resumo do fluxo (passos 1 a 16)"
printf '    verificações: %s\n    falhas: %s\n' "$passos" "$falhas"
if [ "$falhas" -eq 0 ]; then
  printf '\n    \033[1mTodos os passos passaram.\033[0m\n'
  exit 0
fi
printf '\n    \033[1m%s verificação(ões) falhando.\033[0m\n' "$falhas"
exit 1
