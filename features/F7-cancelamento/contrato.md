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
- Estado de partida (segue o Fluxo do avaliador, passo 12): evento **E3** publicado (lotação 5,
  R$ 50,00). Antes de cancelar: comprar E3 pela API com cartão `…0003` (lento, aprovado) → **T5**; e com
  cartão `…0001` → **T6** (código **C6**), esperando T6 ficar `confirmed`.

## Itens verificáveis

### F7-C1 — Cancelar tira da vitrine e da API; compra posterior dá `404 event_not_available`
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/cancelar" -w '\n%{http_code}\n'
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c "map(select(.id==\"$E3\"))"   # []
  curl -s "$WEB/" | grep -c '<E3 na vitrine>'                                                  # 0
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
    "select status, count(*) from ingressos where evento_id='<E3>' group by status;"
  ```
- **Esperado:** T6 (`confirmed`) vira `refunded` e T5 (`pending`) vira `cancelled` em **até 10 s**
  após o cancelamento.
- **Evidência a arquivar:** os dois status e a contagem por status no banco.

### F7-C3 — Irreversível: não edita nem republica
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/editar" -d 'nome=novo' -w '\n%{http_code}\n'   # recusa
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/publicar" -w '\n%{http_code}\n'                # recusa
  docker compose exec -T db psql -U catraca -d catraca -c "select status from eventos where id='<E3>';"               # cancelled
  ```
- **Esperado:** edição e publicação recusadas; o evento permanece `cancelled`; o botão de editar não
  aparece na página.
- **Evidência a arquivar:** as duas recusas e o `status` no banco.

### F7-C4 — Só o organizador dono cancela
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f7-cookB.txt -X POST "$WEB/organizador/eventos/$E4/cancelar" -w '\n%{http_code}\n'   # E4 é de A → recusa
  docker compose exec -T db psql -U catraca -d catraca -c "select status from eventos where id='<E4>';"  # published
  ```
- **Esperado:** B recebe recusa; o evento de A permanece `published` e nenhum dado de A vaza.
- **Evidência a arquivar:** a recusa e o `status` inalterado.

### X11 — Só evento `published` pode ser cancelado
> Cross-feature da aresta E11 (F1→F7). **Pressupõe F1 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** com um evento **E_DRAFT** (rascunho), tentar cancelar.
  ```
  curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E_DRAFT/cancelar" -w '\n%{http_code}\n'   # recusa
  docker compose exec -T db psql -U catraca -d catraca -c "select status from eventos where id='<E_DRAFT>';"  # draft
  ```
- **Esperado:** cancelar rascunho é recusado; o evento continua `draft` e nem aparece na vitrine/API.
- **Evidência a arquivar:** a recusa e o `status`.

### X12 — Os ingressos transicionados são exatamente os que F4 criou
> Cross-feature da aresta E12 (F4→F7). **Pressupõe F4 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** no evento cancelado, listar os ingressos por status; incluir o caso
  de um ingresso `declined` (cartão `…0002`, recusa rápida) **antes** de cancelar.
  ```
  docker compose exec -T db psql -U catraca -d catraca -c \
    "select status, count(*) from ingressos where evento_id='<E3>' group by status order by status;"
  ```
- **Esperado:** os `confirmed` de E3 viraram `refunded`; os `pending` viraram `cancelled`; os `declined`
  permanecem `declined` (não mudam). Nenhum ingresso de outro evento é afetado.
- **Evidência a arquivar:** a contagem por status de E3 e a linha de um `declined` intocado.

### X13 — Compra tardia (`…0004`) continua `cancelled` 45 s depois
> Cross-feature da aresta E13 (F3→F7). **Pressupõe F3 na `main`.** Verificável na onda 4.
- **Comando / efeito observável:** a compra **T5** (cartão `…0004`? usar o `…0004` conforme o passo: a
  compra lenta que o gateway responderá "recusado") foi feita logo antes do cancelamento; aos 45 s:
  ```
  sleep 45
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T5" | jq -r '.status'   # cancelled
  ```
- **Esperado:** mesmo com o gateway respondendo "recusado" depois, T5 continua `cancelled`. A resposta
  tardia **não** muda o status (blindagem em `aplicar_resultado`, F3).
- **Evidência a arquivar:** o status de T5 aos 45 s.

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
| X13 (E13) | X13 — Compra tardia continua `cancelled` |
| X14 (E14) | X14 — B recusado, evento de A publicado |
| X17 (E17) | X17 (parte de F7) — Estornados e Vagas 0 (pleno em F8) |

## Itens não verificáveis com comando

- **"Em até 10 segundos"** é um limite temporal; o comando mede o estado logo após o request. A
  garantia estrita é que a transição é síncrona (no request), o que torna a janela irrelevante na
  prática, mas o avaliador deve observar o prazo cronometrando.
- **A blindagem E13 depende de F3:** se `aplicar_resultado` não consultar o estado do evento, este item
  independe de F7 e reprova em F3 — por isso X13 também deve constar do contrato de F3.
