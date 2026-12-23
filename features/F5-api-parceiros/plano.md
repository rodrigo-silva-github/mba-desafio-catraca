# Plano — F5 API de parceiros

## Pré-requisitos

- **Onda 1 na `main`:** F1 (recurso Evento e `listar_eventos_publicos`/`carregar_evento`), F2 (nada
  de sessão é usado pela API, mas a chave de parceiro convive com a config do produto), F3 (gateway,
  para as compras da API serem confirmadas/recusadas como as da vitrine).
- **Onda 2 na `main`:** F4 com `compra.inventario.abrir_compra` e `vagas_disponiveis` congeladas e
  testadas (o teste de rajada de F4-C4 passa).
- **Ambiente:** `./scripts/up.sh` sobe o produto com a seed carregada; a chave `PARTNER_API_KEY` está
  definida no ambiente do container e documentada no README; `$API=http://localhost:8000`.
- **Modelo:** `ingressos.codigo` é único e `ingressos.comprador_email` existe; `eventos.status` aceita
  `published`/`draft`/`cancelled`.

## Etapas

1. **Ligar a chave e a dependência de autenticação.**
   - O que fazer: ler `PARTNER_API_KEY` da env, criar `exigir_chave` (dependência que lê o cabeçalho `X-Api-Key` via `Header`) que devolve
     401 `{"error":"unauthorized"}` quando o header falta ou não bate; aplicar nas três rotas.
   - Arquivos tocados: `app/catraca/features/api_parceiros/rotas.py`, `app/catraca/config.py`,
     `scripts/seed.sh` (a seed), `README.md` (documenta a chave).
   - Comando que comprova:
     ```
     curl -s -o /dev/null -w '%{http_code}\n' "$API/api/partner/events"        # 401
     curl -s -o /dev/null -w '%{http_code}\n' -H 'X-Api-Key: errada' "$API/api/partner/events"  # 401
     ```

2. **Implementar `GET /api/partner/events`.**
   - O que fazer: chamar `listar_eventos_publicos`, montar cada item com `id`, `name`, `startsAt`
     (ISO-8601 com offset), `priceCents`, `availableSeats = vagas_disponiveis`.
   - Arquivos tocados: `app/catraca/features/api_parceiros/rotas.py`.
   - Comando que comprova:
     ```
     curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq -c '.[]'
     ```

3. **Implementar `POST .../purchases` reusando `abrir_compra`.**
   - O que fazer: modelo Pydantic `CompraRequest` (`buyerEmail` validado pela mesma regra de `contas.servico.email_valido`,
     `cardNumber` com 16 dígitos); resolver evento (404 `event_not_available` se `None`, `draft` ou `cancelled`); chamar
     `abrir_compra`; responder `202` com `{ticketId, code, status:"pending"}`.
   - Arquivos tocados: `app/catraca/features/api_parceiros/rotas.py`.
   - Comando que comprova:
     ```
     curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E1/purchases" \
       -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
       -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'
     ```

4. **Fixar a ordem de validação `422 → 404 → 409`.**
   - O que fazer: garantir que a validação Pydantic roda antes de resolver o evento, e que o erro de
     esgotado de `abrir_compra` é traduzido para `409 sold_out`. Testar que um corpo inválido num
     evento inexistente devolve `422`.
   - Arquivos tocados: `app/catraca/features/api_parceiros/rotas.py`.
   - Comando que comprova:
     ```
     # corpo inválido → 422 (mesmo com evento inexistente)
     curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E1/purchases" \
       -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' -d '{"buyerEmail":"x"}'
     # evento inexistente → 404
     curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/evt_naoexiste/purchases" \
       -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
       -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'
     # sem vaga → 409
     curl -s -w '\n%{http_code}\n' -X POST "$API/api/partner/events/$E_CHEIO/purchases" \
       -H "X-Api-Key: $KEY" -H 'Content-Type: application/json' \
       -d '{"buyerEmail":"ana@example.com","cardNumber":"4000000000000001"}'
     ```

5. **Implementar `GET /api/partner/tickets/{ticket_id}`.**
   - O que fazer: buscar por id; montar `{ticketId, code, eventId, status, checkedIn}`; `None` →
     `404 {"error":"ticket_not_found"}`; `checkedIn` = `check_in_em is not None`.
   - Arquivos tocados: `app/catraca/features/api_parceiros/rotas.py`.
   - Comando que comprova:
     ```
     curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T1" | jq .
     curl -s -w '\n%{http_code}\n' -H "X-Api-Key: $KEY" "$API/api/partner/tickets/tkt_x"  # 404
     ```

6. **Escrever os testes e rodar o gate.**
   - O que fazer: `tests/test_f5_api_parceiros.py` cobrindo 401 nas três rotas, 422/404/409 na ordem,
     202 na compra, 200/404 na consulta; rodar o gate completo.
   - Arquivos tocados: `tests/test_f5_api_parceiros.py`.
   - Comando que comprova:
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f5_api_parceiros.py && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] As três rotas respondem `401` sem `X-Api-Key` e com chave errada.
- [ ] `GET /api/partner/events` devolve só `published` não cancelados, com os cinco campos e
      `availableSeats` = R05.
- [ ] `POST .../purchases` devolve `202` com `{ticketId, code, status:"pending"}`.
- [ ] A ordem `422 → 404 → 409` é observável: corpo inválido no evento inexistente dá `422`.
- [ ] `GET /api/partner/tickets/{ticket_id}` devolve os cinco campos; inexistente dá `404`.
- [ ] A compra pela API reusa `abrir_compra` (nenhum INSERT de ingresso na camada da API).
- [ ] X06 e X07 verificados (rascunho fora da API; compra pela API reduz `availableSeats`).
- [ ] `docker compose --profile testes run --rm testes pytest -q /testes/test_f5_api_parceiros.py`
      passa e `./scripts/gates.sh` passa na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra F4-C4 (R07)** se a API criar ingresso fora de `abrir_compra`: reabre a corrida de vagas.
- **Quebra X06/X07/F5-C1** se a listagem usar qualquer coisa que não `listar_eventos_publicos` ou
  calcular `availableSeats` localmente, divergindo de `vagas_disponiveis`.
- **Quebra o contrato** se os nomes de campo, o envelope de erro ou o status HTTP desviarem de uma
  letra sequer do brief — o avaliador lê a API pela linha de comando.
- **Quebra X09** se o `code` devolvido na compra pela API não for o mesmo código que o check-in (F6) e
  "Meus ingressos" aceitam.
