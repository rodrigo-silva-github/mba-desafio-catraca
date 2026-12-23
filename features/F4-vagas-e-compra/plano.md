# Plano — F4 Vagas, compra na vitrine e Meus ingressos

## Pré-requisitos

- **Onda 1 na `main` (as três ao mesmo tempo):**
  - **F1** — `eventos.servico.carregar_evento`/`listar_eventos_publicos` e o `Evento` com `status`,
    `capacity`, `price_cents` (E02).
  - **F2** — `contas.guardas.exigir_participante` e a rota `/meus-ingressos` protegida (E03).
  - **F3** — `pagamentos.cartao.validar_numero_cartao` e `pagamentos.cliente.solicitar_cobranca` (E04).
- **Alicerce:** dataclass `Ingresso`, `novo_ingresso_id()`, `novo_codigo()`, conexão `dominio.banco.conexao()`;
  a tabela `tickets` com as colunas da spec.
- **Ambiente:** `./scripts/up.sh` sobe produto + banco + gateway com a seed; `$WEB=$API=http://localhost:8000`;
  sessão do participante da seed no README.

## Etapas

1. **Criar a tabela `tickets` com os índices.**
   - O que fazer: colunas `id, code (unique), event_id, comprador_id, buyer_email, price_cents, status,
     card_last4, charge_ref (unique), checked_in_at, created_at, updated_at`; índices
     `tickets(event_id,status)`, `tickets(code)`, `tickets(charge_ref)`, `tickets(comprador_id)`.
   - Arquivos tocados: `app/dominio/esquema.sql`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c '\d tickets'
     docker compose exec -T db psql -U catraca -d catraca -c '\di tickets*'
     ```

2. **Implementar `vagas_ocupadas` e `vagas_disponiveis`.**
   - O que fazer: `COUNT` de `pending`+`confirmed`; disponíveis = `0` se cancelado senão
     `max(0, capacity − ocupadas)`.
   - Arquivos tocados: `app/compra/inventario.py`.
   - Comando que comprova:
     ```
     python3 -c "import app.compra.inventario as i; print(i.vagas_disponiveis.__doc__)"
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select status, count(*) from tickets where event_id='$E1' group by status;"
     ```

3. **Implementar `abrir_compra` com o lock transacional e a acionamento da cobrança.**
   - O que fazer: tx → `SELECT … FROM events WHERE id=$1 FOR UPDATE` → checar status (`EventoIndisponivel`)
     → contar vagas (`Esgotado`) → `INSERT` ingresso `pending` com preço congelado e código único
     (retry) → commit → `solicitar_cobranca` → gravar `charge_ref`.
   - Arquivos tocados: `app/compra/inventario.py`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select id,status,price_cents,charge_ref from tickets order by created_at desc limit 3;"
     ```

4. **Montar a vitrine com disponibilidade e a compra do participante.**
   - O que fazer: `GET /` lista publicados com `vagas_disponiveis`; sem vaga, mostra `Ingressos
     esgotados`; `POST /eventos/{id}/comprar` (campo `cartao`) sob `exigir_participante`, validando o
     cartão antes; sucesso → `302 /meus-ingressos`; sem vaga → `409`.
   - Arquivos tocados: `app/web/rotas_vitrine.py`, `app/web/templates/vitrine.html`.
   - Comando que comprova:
     ```
     curl -s "$WEB/" | grep -c 'Jazz no Porão'
     curl -s -c /tmp/part.txt -b /tmp/part.txt -X POST "$WEB/sessao" \
       --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null
     curl -s -b /tmp/part.txt -X POST "$WEB/eventos/$E1/comprar" \
       --data-urlencode 'cartao=4000000000000001' -o /dev/null -w '%{http_code} %{redirect_url}\n'
     ```

5. **Montar "Meus ingressos".**
   - O que fazer: `GET /meus-ingressos` lista os ingressos do participante (evento, status rótulo pt-BR,
     código), mais recentes primeiro.
   - Arquivos tocados: `app/web/rotas_contas.py`, `app/web/templates/meus_ingressos.html`.
   - Comando que comprova:
     ```
     curl -s -b /tmp/part.txt "$WEB/meus-ingressos" | grep -Eo 'Jazz no Porão|Pendente|[A-Z0-9]{8}'
     ```

6. **Escrever o teste de rajada (R07) e os demais testes, e rodar o gate.**
   - O que fazer: `tests/test_concorrencia.py` — 3 rodadas, cada uma num evento novo de lotação 5, com 30
     compras simultâneas, exigindo exatamente 5 sucessos e 25 `Esgotado`, e conferindo o banco; mais os
     testes de vitrine, esgotado e "Meus ingressos".
   - Arquivos tocados: `tests/test_concorrencia.py`, `tests/test_compra.py`.
   - Comando que comprova:
     ```
     pytest tests/test_concorrencia.py tests/test_compra.py -q && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] Compra na vitrine nasce `pending`, com código único, já ocupando vaga, e aparece em "Meus
      ingressos" com evento, status e código (F4-C1).
- [ ] Compra pendente ocupa vaga; a recusa libera e a aprovação mantém (F4-C2).
- [ ] Sem vaga, a vitrine exibe "Ingressos esgotados" (F4-C3).
- [ ] 30 compras simultâneas num evento de lotação 5 dão exatamente 5 sucessos e 25 `Esgotado`, em 3
      rodadas em eventos novos; o banco nunca passa de 5 ocupadas (F4-C4).
- [ ] Evento cancelado tem `vagas_disponiveis = 0` (F4-C5, onda 4 com F7).
- [ ] O preço gravado no ingresso é o vigente no momento da compra (F4-C6).
- [ ] `vagas_ocupadas`/`vagas_disponiveis`/`abrir_compra` são a única implementação da regra de vaga.
- [ ] `pytest tests/test_concorrencia.py tests/test_compra.py` passa e `./scripts/gates.sh` passa.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra F5 (E07):** se a API criar ingresso fora de `abrir_compra`, a corrida de R07 volta — F5-C3/F5-C6
  e a rajada do brief falham.
- **Quebra F6 (E09):** se o código de "Meus ingressos" não for o mesmo `tickets.code` que o check-in lê, o
  check-in recusa código válido.
- **Quebra F7 (E12):** se `declined` for contado em `vagas_ocupadas`, a recusa não libera vaga; se o
  cancelamento não achar os ingressos por `(event_id, status)`, deixa `pending`/`confirmed` para trás.
- **Quebra F8 (E16):** se a receita usar o preço atual do evento em vez de `tickets.price_cents`, o painel
  soma errado.
- **Quebra X02/X05:** se a compra não gravar o preço do evento no ingresso, o "R$ 100,00" vira outro valor.
- **Quebra X03:** se "Meus ingressos" não filtrar por `comprador_id`, vaza a lista de outro participante.
- **Delta de interface:** `abrir_compra` recebe `card_number` a mais do que a F5 supôs; a F5 tem de passar
  o cartão (senão o gateway não decide e X04 falha).
