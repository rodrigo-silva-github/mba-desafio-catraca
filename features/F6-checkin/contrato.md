# Contrato — F6 Check-in

**Onda:** 3
**Provê:** o check-in por código na página de gestão com a lista ordenada de mensagens de R10 e o
registro de `checkedIn` usado pelo painel.
**Consome:** F1 (página de gestão, R04), F4 (código, status e `checkedIn` do ingresso) e F2 (guarda
de organizador e recorte do evento próprio).
**Relações cobertas:** E08 (F1→F6, critério X08), E09 (F4→F6, critério X09), E10 (F2→F6, critério X10).

## Pré-requisitos de ambiente

- Subida: `./scripts/up.sh`. Derrubar: `./scripts/down.sh`. Gates: `./scripts/gates.sh`.
- Endereços: `$WEB=http://localhost:8000`. A página de gestão é a URL própria do evento (R04), sob
  `$WEB/organizador/eventos/{id}`.
- Contas da seed: organizador A, organizador B e (para X) participante. Credenciais no README.
- Estado de partida: ver a seção **Estado de partida** abaixo — a seed cria só os usuários. Para os
  comandos com sessão, autenticar como A guardando o cookie em `/tmp/catraca-f6-cookA.txt` (e B em
  `/tmp/catraca-f6-cookB.txt`).
- Os arquivos de cookie (`/tmp/catraca-f6-*.txt`) são **privados desta feature de propósito**: assim a
  avaliação de F6 não colide com a de outra feature — nem com outra execução de F6 — na mesma máquina.

## Estado de partida

A **seed cria só os usuários** — os ids deste contrato têm de ser criados antes. Ele usa: **E1**
(publicado) com dois ingressos — **C1** (`confirmed`, comprado na vitrine com o cartão `…0001`) e
**C2** (`pending`, comprado pela API com o cartão `…0004`) —, sendo **T1** o `ticketId` do ingresso de
código C1; **E3** (cancelado) com um `confirmed` de código **C6**; e **E2** (outro evento) com um
código qualquer, para o X09.

**Caminho rápido — o Fluxo do avaliador.** Rodar uma vez, do diretório do repositório:

```bash
WEB=$WEB KEY=$KEY ./scripts/fluxo-do-avaliador.sh
```

Leva ~3 min (esperas de 30 e 45 s de propósito) e imprime os ids que cria (`E1 = evt_…`, `C1 = …`,
`E3 = evt_…`, `C6 = …`). Ao final ele deixa **E1** publicado com o **C1 já com check-in** (passo 10) —
então, para os itens que esperam "Entrada liberada" (F6-C1/C2/C3), é preciso **desfazer esse check-in**
antes (o `update` está no caminho manual abaixo) —, **E3** cancelado e **E4**/**E5** esgotados.

**Caminho manual — exatamente o estado deste contrato.**

```bash
export WEB=http://localhost:8000
export API=$WEB
export KEY=catraca-parceiro-local
JAR_A=/tmp/catraca-f6-cookA.txt
JAR_B=/tmp/catraca-f6-cookB.txt
JAR_P=/tmp/catraca-f6-participante.txt
MES_QUE_VEM=$(date -d "+1 month" +%Y-%m-%dT20:00 2>/dev/null || python3 -c 'import datetime as d; print((d.date.today()+d.timedelta(days=31)).isoformat()+"T20:00")')   # `date -d` é do GNU date; no macOS a data sai do python3

curl -s -c "$JAR_A" -o /dev/null -d 'email=ana.organizadora@catraca.dev&senha=organizador123' "$WEB/entrar"
curl -s -c "$JAR_B" -o /dev/null -d 'email=bruno.organizador@catraca.dev&senha=organizador123' "$WEB/entrar"
curl -s -c "$JAR_P" -o /dev/null -d 'email=paula.participante@catraca.dev&senha=participante123' "$WEB/entrar"

criar() {  # nome lotacao preco -> id do evento (o Location do 303 traz o id)
  curl -s -b "$JAR_A" -c "$JAR_A" -D - -o /dev/null -X POST "$WEB/organizador/eventos" \
    --data-urlencode "nome=$1" --data-urlencode "inicio=$MES_QUE_VEM" \
    --data-urlencode "local=Bar do Zé" --data-urlencode "lotacao=$2" --data-urlencode "preco=$3" \
  | grep -i '^location:' | sed 's#.*/organizador/eventos/##; s/?.*//' | tr -d '\r'
}

# E1 publicado
E1=$(criar "E1 - Jazz no Porão" 3 "100,00")
curl -s -b "$JAR_A" -o /dev/null -X POST "$WEB/organizador/eventos/$E1/publicar"

# C1: compra na vitrine com o cartão 0001 (confirma em 2–5 s)
curl -s -b "$JAR_P" -o /dev/null -X POST "$WEB/eventos/$E1/compras" --data-urlencode "cartao=4000000000000001"
sleep 6
C1=$(curl -s -b "$JAR_P" "$WEB/meus-ingressos" | grep -o 'class="codigo">[A-Z0-9]*' | head -1 | sed 's/.*>//')
T1=$(docker compose exec -T db psql -U catraca -d catraca -tAc "select id from ingressos where codigo='$C1'")

# C2: compra pela API com o cartão 0004 (fica pending 30–40 s; o check-in de F6-C4 tem de ser feito
# dentro dessa janela — depois ele vira declined, que ainda cai no ramo "não confirmado")
C2=$(curl -s -X POST "$API/api/partner/events/$E1/purchases" \
  -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"buyerEmail":"c2@example.com","cardNumber":"4000000000000004"}' | jq -r '.code')

# E3 publicado, um confirmed (C6) e depois cancelado
E3=$(criar "E3 - Workshop" 5 "50,00")
curl -s -b "$JAR_A" -o /dev/null -X POST "$WEB/organizador/eventos/$E3/publicar"
C6=$(curl -s -X POST "$API/api/partner/events/$E3/purchases" \
  -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"buyerEmail":"c6@example.com","cardNumber":"4000000000000001"}' | jq -r '.code')
sleep 6
curl -s -b "$JAR_A" -o /dev/null -X POST "$WEB/organizador/eventos/$E3/cancelar"

# E2 (outro evento), com um código, para o X09
E2=$(criar "E2 - Roda de Conversa" 5 "20,00")
curl -s -b "$JAR_A" -o /dev/null -X POST "$WEB/organizador/eventos/$E2/publicar"
C3=$(curl -s -X POST "$API/api/partner/events/$E2/purchases" \
  -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"buyerEmail":"c3@example.com","cardNumber":"4000000000000001"}' | jq -r '.code')

echo "E1=$E1 C1=$C1 T1=$T1 C2=$C2 E3=$E3 C6=$C6 E2=$E2 C3=$C3"
```

**Os itens compartilham o C1.** F6-C1 usa o C1 ("Entrada liberada" e, na repetição, "já utilizado");
F6-C2 e F6-C3 voltam a esperar "Entrada liberada". Cada item começa do **estado de partida** — do C1
`confirmed` e **sem check-in**. Se você rodou o Fluxo (ou um item anterior), zere o check-in antes do
item seguinte:

```bash
docker compose exec -T db psql -U catraca -d catraca -c "update ingressos set check_in_em=null where codigo='$C1';"
```

## Itens verificáveis

### F6-C1 — As cinco mensagens exatas, na ordem de R10
- **Comando / efeito observável:** na página de gestão de E1 (logado como A), submeter o formulário de
  check-in, um por vez, com: um código inexistente (`ZZZZZZZZ`); um `pending` (C2); repetir C1 depois
  de já usado. Em E3 (cancelado), abrir a página.
  ```
  # `-d` já implica POST. NÃO use `-X POST` junto de `-L`: o curl reusa o POST no alvo do
  # redirect 303 (a página de gestão, uma rota GET) e a resposta vira 405, sem a mensagem.
  curl -sL -b /tmp/catraca-f6-cookA.txt -d 'codigo=ZZZZZZZZ' "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Ingresso inválido para este evento'
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C2"       "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Ingresso não confirmado'
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C1"       "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Entrada liberada'
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C1"       "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Ingresso já utilizado'
  curl -s -b /tmp/catraca-f6-cookA.txt "$WEB/organizador/eventos/$E3" | grep -o 'Evento cancelado'
  ```
- **Esperado:** exatamente, na ordem pedida: `Ingresso inválido para este evento`, `Ingresso não
  confirmado`, `Entrada liberada`, `Ingresso já utilizado` (na repetição) e `Evento cancelado` na
  página de E3 (no lugar do campo de check-in, ou como resposta ao submeter).
- **Evidência a arquivar:** as cinco saídas (ou screenshots das cinco situações).

### F6-C2 — Check-in de um `confirmed` grava `checkedIn` e o painel conta Check-ins 1
- **Comando / efeito observável:** submeter C1 (confirmed); consultar o ingresso pela API e o painel.
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C1" "$WEB/organizador/eventos/$E1/check-in"
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T1" | jq '.checkedIn'   # true
  docker compose exec -T db psql -U catraca -d catraca -c "select check_in_em from ingressos where codigo='$C1';"
  ```
- **Esperado:** `checkedIn` vira `true`; `check_in_em` deixa de ser NULL; `status` continua
  `confirmed`; o painel de E1 passa a mostrar **Check-ins 1** (e Confirmados inalterado).
- **Evidência a arquivar:** o `checkedIn` retornado, a linha do banco e o número de Check-ins do painel.

### F6-C3 — O mesmo código não libera duas vezes
- **Comando / efeito observável:** submeter C1 duas vezes seguidas.
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C1" "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Entrada liberada'
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C1" "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Ingresso já utilizado'
  ```
- **Esperado:** a primeira resposta é `Entrada liberada`; a segunda é `Ingresso já utilizado`; o
  painel **continua** mostrando Check-ins 1 (o timestamp não é reescrito).
- **Corrida (o encontro com F7):** a idempotência vale também contra o cancelamento, e o comando
  acima não a exercita. `tests/test_concorrencia_edicao_e_cancelamento.py` cancela o evento entre a
  leitura do ingresso e a gravação do check-in e exige que o produto **não** marque como usado um
  ingresso que virou `refunded` e **não** diga "Entrada liberada" — a resposta tem de ser
  `Evento cancelado`.
- **Evidência a arquivar:** as duas mensagens, o número de Check-ins após a segunda e o teste da
  corrida em verde.

### F6-C4 — `pending` responde "Ingresso não confirmado" e não é marcado
- **Comando / efeito observável:** submeter C2 (pending).
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -d "codigo=$C2" "$WEB/organizador/eventos/$E1/check-in" | grep -o 'Ingresso não confirmado'
  docker compose exec -T db psql -U catraca -d catraca -c "select status, check_in_em from ingressos where codigo='$C2';"
  ```
- **Esperado:** mensagem `Ingresso não confirmado`; no banco, `check_in_em` continua NULL e o
  `status` **não** vira `confirmed` (não é marcado como utilizado). Rode o check-in **dentro** da
  janela de 30–40 s da compra de C2 para o `status` ainda ser `pending`; depois disso ele é
  `declined`, que cai no mesmo ramo e também não marca.
- **Evidência a arquivar:** a mensagem e a linha do banco.

### X08 — Formulário de check-in na página de gestão; cancelado mostra "Evento cancelado"
> Cross-feature da aresta E08 (F1→F6). **Pressupõe F1 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:** abrir a página de gestão (URL própria de R04) de um evento publicado
  e de um cancelado.
- **Esperado:** o evento publicado tem o **campo de check-in**; o cancelado mostra `Evento cancelado`
  no lugar do campo.
- **Evidência a arquivar:** os dois trechos de HTML (ou screenshots).

### X09 — O código de "Meus ingressos" é o aceito; não cruza eventos
> Cross-feature da aresta E09 (F4→F6). **Pressupõe F4 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:** usar o código exibido em "Meus ingressos" (comprando E1 na vitrine)
  no check-in de E1 (aceita); usar o código de um ingresso de **outro** evento (E2) no check-in de E1.
- **Esperado:** o código de E1 → `Entrada liberada` (quando confirmed); o código de E2 → `Ingresso
  inválido para este evento` (E1). O mesmo código comprado na vitrine e o comprado pela API valem.
- **Evidência a arquivar:** as duas mensagens.

### X10 — O organizador B não faz check-in no evento de A
> Cross-feature da aresta E10 (F2→F6). **Pressupõe F2 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f6-cookB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d "codigo=$C1" -w '\n%{http_code}\n'
  ```
- **Esperado:** recusa (o formulário não é servido / a mensagem de sucesso `Entrada liberada` **não**
  aparece); nenhum dado de E1 vaza no corpo além do que R13 permite. O `checkedIn` de C1 não muda.
- **Evidência a arquivar:** o status/HTML da tentativa de B e a confirmação de que C1 não foi marcado.

## Mapa critério → item

| Critério (PRD) | Item do contrato |
|---|---|
| F6-C1 | F6-C1 — As cinco mensagens na ordem |
| F6-C2 | F6-C2 — Grava `checkedIn`, painel Check-ins 1 |
| F6-C3 | F6-C3 — Não libera duas vezes |
| F6-C4 | F6-C4 — `pending` não confirmado e não marcado |
| X08 (E08) | X08 — Campo de check-in / Evento cancelado |
| X09 (E09) | X09 — Código de "Meus ingressos" e não cruzamento |
| X10 (E10) | X10 — B não faz check-in no evento de A |

## Itens não verificáveis com comando

- **A redação exata da mensagem "na tela"** depende do template; o contrato verifica por `grep` sobre o
  HTML. Se a página usar acentuação/HTML escapado, a verificação passa a ser por inspeção visual.
- **R10 admite "Evento cancelado no lugar do campo OU na lista"** — este contrato assume a primeira
  forma (campo escondido). Se a implementação escolher a segunda, o item X08 e a última linha de F6-C1
  passam a ser pela lista ao submeter.
