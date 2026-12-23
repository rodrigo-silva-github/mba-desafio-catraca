# Contrato — F8 Painel do evento

**Onda:** 4
**Provê:** as seis contas do painel com as definições de R12 (Confirmados, Pendentes, Check-ins,
Vagas disponíveis, Receita pelo preço vigente por compra, Estornados).
**Consome:** F1 (página de gestão, R04), F4 (ingressos e `preco_centavos` de compra), F6 (check-ins),
F7 (transições de cancelamento) e F2 (escopo do organizador).
**Relações cobertas:** E15 (F1→F8, X15), E16 (F4→F8, X16), E17 (F7→F8, X17 — também registrado no
contrato de F7), E18 (F2→F8, X18).

## Pré-requisitos de ambiente

- Subida: `./scripts/up.sh`. Derrubar: `./scripts/down.sh`. Gates: `./scripts/gates.sh`.
- Endereços: `$WEB=http://localhost:8000`; `$API=http://localhost:8000`; página de gestão em
  `$WEB/organizador/eventos/{id}` (R04), onde vive o painel.
- Contas da seed: organizador A, organizador B e participante. Chave da API em `$KEY`. Sessões em
  `/tmp/catraca-f8-cookA.txt`/`/tmp/catraca-f8-cookB.txt`.
- Os arquivos de cookie (`/tmp/catraca-f8-*.txt`) são **privados desta feature de propósito**: assim a
  avaliação de F8 não colide com a de outra feature — nem com outra execução de F8 — na mesma máquina.
- Estados de partida: **(a)** evento **E1** (do Fluxo, passo 9) com três compras confirmadas de
  R$ 100,00, R$ 100,00 e R$ 150,00 → Confirmados 3, Receita R$ 350,00. **(b)** evento **E3** cancelado
  (passo 14) → Confirmados 0, Estornados 1. **(c)** um evento de A para o teste de escopo por B.

## Itens verificáveis

### F8-C1 — Confirmados inclui os check-ins; Check-ins conta só confirmados com check-in
- **Comando / efeito observável:** em E1, fazer check-in de um dos confirmados (ver F6) e abrir o
  painel.
  ```
  curl -s -b /tmp/catraca-f8-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1'
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E1"            # ler o bloco do painel
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status, count(*) filter (where check_in_em is not null) as com_checkin, count(*) \
     from ingressos where evento_id='<E1>' group by status;"
  ```
- **Esperado:** após 1 check-in, **Confirmados continua igual** ao total `confirmed` (inclui o usado) e
  **Check-ins = 1**.
- **Evidência a arquivar:** o bloco do painel e a linha de contagem do banco.

### F8-C2 — Receita pelo preço de cada compra, não o preço atual
- **Comando / efeito observável:** no evento com três confirmados de R$ 100, R$ 100 e R$ 150 (o preço
  foi alterado entre as compras), abrir o painel.
  ```
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E1" | grep -o 'Receita[^0-9]*R\$ [0-9.,]*'
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select sum(preco_centavos) from ingressos where evento_id='<E1>' and status='confirmed';"
  ```
- **Esperado:** painel mostra **Receita R$ 350,00**; a soma no banco é `35000` centavos (não o preço
  atual do evento multiplicado pelo número de compras).
- **Evidência a arquivar:** o texto do painel e a soma em centavos.

### F8-C3 — Estornados conta `refunded` e não entra em Confirmados nem Receita
- **Comando / efeito observável:** em E3 (cancelado), abrir o painel; comparar com as contagens.
  ```
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E3"
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status, count(*) from ingressos where evento_id='<E3>' group by status;"
  ```
- **Esperado:** **Estornados** igual ao número de `refunded`; **Confirmados 0** e **Receita R$ 0,00**
  (os estornados não entram em nenhum dos dois).
- **Evidência a arquivar:** o bloco do painel de E3 e a contagem por status.

### F8-C4 — Vagas disponíveis é o número de R05, zero em cancelado
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E1" | grep -o 'Vagas disponíveis[^0-9]*[0-9]*'
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c "map(select(.id==\"$E1\")) | .[0].availableSeats"
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E3" | grep -o 'Vagas disponíveis[^0-9]*[0-9]*'   # 0
  ```
- **Esperado:** em E1, o painel de Vagas disponíveis **iguala** o `availableSeats` da API; em E3
  (cancelado) é **0**.
- **Evidência a arquivar:** os dois números do painel e o `availableSeats`.

### F8-C5 — Os seis números batem com o estado dos ingressos no fim do fluxo
- **Comando / efeito observável:** ao final do Fluxo do avaliador (passos 9, 10, 14, 15), abrir o
  painel de cada evento e conferir os seis números contra o banco.
  ```
  for e in $E1 $E3 $E4; do
    curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$e"; \
    docker compose exec -T db psql -U catraca -d catraca -c "select status,count(*) from ingressos where evento_id='$e' group by status;"
  done
  ```
- **Esperado:** por evento, os seis números do painel conferem com as contagens reais (E1 passo 10:
  Confirmados 3, Pendentes 0, Check-ins 1, Vagas 0, Receita R$ 350,00, Estornados 0; E3 passo 14:
  0/0/0/0/R$ 0,00/1; E4 passo 15: Confirmados 5, Vagas 0).
- **Evidência a arquivar:** o painel e a contagem de cada evento.

### X15 — O painel aparece na mesma página de gestão, para o dono
> Cross-feature da aresta E15 (F1→F8). **Pressupõe F1 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** abrir a URL própria de gestão de E1 logado como A.
  ```
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E1" | grep -c 'Confirmados'
  ```
- **Esperado:** o painel (os seis rótulos) aparece na **mesma** página da edição/check-in (R04), para o
  organizador dono.
- **Evidência a arquivar:** o trecho de HTML com os seis rótulos.

### X16 — Três compras de R$ 100, R$ 100 e R$ 150 → Confirmados 3 e Receita R$ 350,00
> Cross-feature da aresta E16 (F4→F8). **Pressupõe F4 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** no evento com essas três compras confirmadas, abrir o painel.
- **Esperado:** **Confirmados 3** e **Receita R$ 350,00**.
- **Evidência a arquivar:** o bloco do painel.

### X17 — No evento cancelado: Estornados = confirmados de antes e Vagas 0
> Cross-feature da aresta E17 (F7→F8). **Verificação plena aqui.** Verificável na onda 4 (com F7).
- **Comando / efeito observável:** em E3 (cancelado), abrir o painel e conferir.
  ```
  curl -s -b /tmp/catraca-f8-cookA.txt "$WEB/organizador/eventos/$E3"
  ```
- **Esperado:** **Estornados** igual ao número de confirmados que E3 tinha antes de cancelar;
  **Vagas disponíveis 0**; Confirmados 0 e Receita R$ 0,00.
- **Evidência a arquivar:** o bloco do painel de E3.

### X18 — O organizador B não vê nenhum número do painel de um evento de A
> Cross-feature da aresta E18 (F2→F8). **Pressupõe F2 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f8-cookB.txt "$WEB/organizador/eventos/$E1" | grep -c 'Confirmados'          # 0
  curl -s -b /tmp/catraca-f8-cookB.txt "$WEB/organizador/eventos/$E1" | grep -c '<nome de E1>'         # 0
  ```
- **Esperado:** nem pela lista da área de organizador nem pela URL direta B vê números (ou nome) do
  evento de A.
- **Evidência a arquivar:** as saídas de B.

## Mapa critério → item

| Critério (PRD) | Item do contrato |
|---|---|
| F8-C1 | F8-C1 — Confirmados inclui check-in; Check-ins conta confirmados |
| F8-C2 | F8-C2 — Receita pelo preço vigente por compra |
| F8-C3 | F8-C3 — Estornados separado de Confirmados/Receita |
| F8-C4 | F8-C4 — Vagas = R05, zero em cancelado |
| F8-C5 | F8-C5 — Os seis números no fim do fluxo |
| X15 (E15) | X15 — Painel na página de gestão do dono |
| X16 (E16) | X16 — Confirmados 3 / Receita R$ 350,00 |
| X17 (E17) | X17 — Estornados e Vagas 0 no cancelado |
| X18 (E18) | X18 — B não vê o painel de A |

## Itens não verificáveis com comando

- **A formatação exata "R$ 350,00"** (separador de milhar, vírgula decimal) depende do template; o
  contrato verifica por `grep` a string esperada. Ajustar o `grep` ao formato do produto se necessário.
- **O efeito visual do painel de B** (ausência total de números) é melhor conferido por inspeção/screenshot
  do que por um único `grep`, que prova ausência de um rótulo específico.
