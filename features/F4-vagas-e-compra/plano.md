# Plano — F4 Vagas, compra na vitrine e Meus ingressos

## Pré-requisitos

- **Onda 1 na `main` (as três ao mesmo tempo):**
  - **F1** — `eventos.servico.carregar_evento`/`listar_eventos_publicos` e o `Evento` com `status`,
    `lotacao` e `preco_centavos` (E02).
  - **F2** — `contas.guardas.exigir_participante` e a rota `/meus-ingressos` protegida (E03).
  - **F3** — `pagamentos.cliente.validar_cartao` e `pagamentos.cliente.solicitar_cobranca` (E04).
- **Alicerce:** dataclass `Ingresso`, `novo_ingresso_id()`, `novo_codigo()`, conexão
  `catraca.db.conexao()`; a tabela `ingressos` com as colunas da spec.
- **Ambiente:** `./scripts/up.sh` sobe produto + banco + gateway com a seed; `$WEB=$API=http://localhost:8000`;
  sessão do participante da seed no README.

## Etapas

1. **Criar a tabela `ingressos` com os índices.**
   - O que fazer: colunas `id, codigo (unique), evento_id, status, canal, comprador_usuario_id,
     comprador_email, preco_centavos, final_cartao, referencia_pagamento (unique), check_in_em,
     resposta_do_gateway_em, criado_em, atualizado_em`; índices `ingressos(evento_id,status)`,
     `ingressos(codigo)`, `ingressos(referencia_pagamento)`, `ingressos(comprador_usuario_id)`.
   - Arquivos tocados: `app/catraca/migracoes/0001_inicial.sql`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c '\d ingressos'
     docker compose exec -T db psql -U catraca -d catraca -c '\di ingressos*'
     ```

2. **Implementar `vagas_ocupadas` e `vagas_disponiveis`.**
   - O que fazer: `COUNT` de `pending`+`confirmed`; disponíveis = `0` se cancelado senão
     `max(0, lotacao − ocupadas)`.
   - Arquivos tocados: `app/catraca/features/compra/inventario.py`.
   - Comando que comprova:
     ```
     docker compose exec -T app python3 -c "import catraca.features.compra.inventario as i; print(i.vagas_disponiveis.__doc__)"
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select status, count(*) from ingressos where evento_id='$E1' group by status;"
     ```

3. **Implementar `abrir_compra` com o lock transacional e o disparo da cobrança.**
   - O que fazer: tx → `SELECT … FROM eventos WHERE id=$1 FOR UPDATE` → checar status
     (`ERRO_EVENTO_INDISPONIVEL`) → contar vagas (`ERRO_ESGOTADO`) → `INSERT` ingresso `pending` com
     preço congelado, código único (retry) e `referencia_pagamento` → commit; a rota então chama
     `solicitar_cobranca`.
   - Arquivos tocados: `app/catraca/features/compra/inventario.py`, `app/catraca/features/compra/rotas.py`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select id,status,preco_centavos,referencia_pagamento from ingressos order by criado_em desc limit 3;"
     ```

4. **Montar a vitrine com disponibilidade e a compra do participante.**
   - O que fazer: `GET /` lista publicados com `vagas_disponiveis`; sem vaga, mostra `Ingressos
     esgotados`; `POST /eventos/{id}/compras` (campo `cartao`) sob `exigir_participante`, validando o
     cartão antes; sucesso → `303 /meus-ingressos`; sem vaga → `409`.
   - Arquivos tocados: `app/catraca/features/compra/rotas.py`, `app/catraca/templates/vitrine.html`.
   - Comando que comprova:
     ```
     curl -s "$WEB/" | grep -c 'Jazz no Porão'
     curl -s -c /tmp/catraca-f4-part.txt -b /tmp/catraca-f4-part.txt -X POST "$WEB/entrar" \
       --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null
     curl -s -b /tmp/catraca-f4-part.txt -X POST "$WEB/eventos/$E1/compras" \
       --data-urlencode 'cartao=4000000000000001' -o /dev/null -w '%{http_code} %{redirect_url}\n'
     ```

5. **Montar "Meus ingressos".**
   - O que fazer: `GET /meus-ingressos` lista os ingressos do participante (evento, status rótulo pt-BR,
     código), mais recentes primeiro.
   - Arquivos tocados: `app/catraca/features/compra/rotas.py`, `app/catraca/templates/meus_ingressos.html`.
   - Comando que comprova:
     ```
     curl -s -b /tmp/catraca-f4-part.txt "$WEB/meus-ingressos" | grep -Eo 'Jazz no Porão|Pendente|[A-Z0-9]{8}'
     ```

6. **Escrever o teste de rajada (R07) e os demais testes, e rodar o gate.**
   - O que fazer: `tests/test_concorrencia.py` — 3 rodadas, cada uma num evento novo de lotação 5, com 30
     compras simultâneas, exigindo exatamente 5 sucessos e 25 recusas, e conferindo o banco; mais os
     testes de vitrine, esgotado e "Meus ingressos" em `tests/test_f4_vagas_e_compra.py`.
   - Arquivos tocados: `tests/test_concorrencia.py`, `tests/test_f4_vagas_e_compra.py`.
   - Comando que comprova:
     ```
     docker compose --profile testes run --rm testes \
       pytest -q /testes/test_concorrencia.py /testes/test_f4_vagas_e_compra.py && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] Compra na vitrine nasce `pending`, com código único, já ocupando vaga, e aparece em "Meus
      ingressos" com evento, status e código (F4-C1).
- [ ] Compra pendente ocupa vaga; a recusa libera e a aprovação mantém (F4-C2).
- [ ] Sem vaga, a vitrine exibe "Ingressos esgotados" (F4-C3).
- [ ] 30 compras simultâneas num evento de lotação 5 dão exatamente 5 sucessos e 25 recusas, em 3
      rodadas em eventos novos; o banco nunca passa de 5 ocupadas (F4-C4).
- [ ] Evento cancelado tem `vagas_disponiveis = 0` (F4-C5, onda 4 com F7).
- [ ] O preço gravado no ingresso é o vigente no momento da compra (F4-C6).
- [ ] `vagas_ocupadas`/`vagas_disponiveis`/`abrir_compra` são a única implementação da regra de vaga.
- [ ] `docker compose --profile testes run --rm testes pytest -q /testes/test_concorrencia.py
      /testes/test_f4_vagas_e_compra.py` passa e `./scripts/gates.sh` passa.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra F5 (E07):** se a API criar ingresso fora de `abrir_compra`, a corrida de R07 volta — F5-C3/F5-C6
  e a rajada do brief falham.
- **Quebra F6 (E09):** se o código de "Meus ingressos" não for o mesmo `ingressos.codigo` que o check-in lê,
  o check-in recusa código válido.
- **Quebra F7 (E12):** se `declined` for contado em `vagas_ocupadas`, a recusa não libera vaga; se o
  cancelamento não achar os ingressos por `(evento_id, status)`, deixa `pending`/`confirmed` para trás.
- **Quebra F8 (E16):** se a receita usar o preço atual do evento em vez de `ingressos.preco_centavos`, o
  painel soma errado.
- **Quebra X02/X05:** se a compra não gravar o preço do evento no ingresso, o "R$ 100,00" vira outro valor.
- **Quebra X03:** se "Meus ingressos" não filtrar por `comprador_usuario_id`, vaza a lista de outro
  participante.
- **Delta de interface:** `abrir_compra` recebe `canal` e `final_cartao` (a F4 spec decidiu isso); a F5 tem
  de passar o cartão (senão o gateway não decide e X04 falha).
