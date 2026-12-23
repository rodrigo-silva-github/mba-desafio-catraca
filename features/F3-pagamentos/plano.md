# Plano — F3 Pagamentos

## Pré-requisitos

- **Alicerce na `main`:** dataclass `Ingresso`, conexão `catraca.db.conexao()`. As colunas
  `ingressos.referencia_pagamento` e `ingressos.final_cartao` existem (criadas no alicerce/F4).
- **Compose/serviço `gateway`:** o `compose.yaml` já define o serviço `gateway` (porta 8099, variável
  `GATEWAY_SPEED`) e o produto recebe `GATEWAY_URL` e `URL_PUBLICA`.
- **F4 (onda 2, posterior):** `abrir_compra` preenche `final_cartao` e `referencia_pagamento`; a rota que
  abriu a compra aciona `solicitar_cobranca`. Sem F4 não há ingresso pendente para resolver — F3 provê o
  caminho, F4 o dispara.
- **F1/F7 (para a blindagem):** o estado `cancelled` do evento é lido por `aplicar_resultado`; a prova de
  F3-C6/X13 depende do cancelamento de F7 (onda 4).
- **Ambiente:** `./scripts/up.sh` sobe produto + banco + gateway com a seed; `$WEB=$API=http://localhost:8000`;
  `$KEY` = chave de parceiro.

## Etapas

1. **Implementar o gateway simulado (serviço `gateway`).**
   - O que fazer: `POST /cobrancas` decide pelo final do cartão (0001/0003 aprovam; 0002/0004/outros
     recusam), responde `202` na hora e agenda um `POST` para o `callback_url` com
     `{"referencia","resultado"}` conforme o atraso de `GATEWAY_SPEED`; `GET /saude` responde `200`.
   - Arquivos tocados: `gateway/gateway/main.py`, `gateway/gateway/regras.py`, `gateway/Dockerfile`.
   - Comando que comprova:
     ```
     curl -s -o /dev/null -w '%{http_code}\n' "http://localhost:8099/saude"                  # 200
     curl -s -X POST "http://localhost:8099/cobrancas" -H 'Content-Type: application/json' \
       -d '{"referencia":"cob_teste","final_cartao":"0001","valor_centavos":10000,"callback_url":"http://app:8000/internos/pagamentos/callback"}' \
       -w '\n%{http_code}\n'                                                                    # 202 imediato
     ```

2. **Implementar `pagamentos.cliente.solicitar_cobranca`.**
   - O que fazer: montar o corpo (`referencia` de `ingresso.referencia_pagamento`, `final_cartao` de
     `ingresso.final_cartao`, `valor_centavos` de `ingresso.preco_centavos`, `callback_url`), `POST` para
     `GATEWAY_URL/cobrancas` e não bloquear a resposta ao comprador (R06).
   - Arquivos tocados: `app/catraca/features/pagamentos/cliente.py`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select id,referencia_pagamento,status from ingressos order by criado_em desc limit 3;"
     ```

3. **Implementar a rota de callback e `pagamentos.webhook.aplicar_resultado`.**
   - O que fazer: `POST /internos/pagamentos/callback` valida o corpo e chama `aplicar_resultado`, que
     trava a linha por `referencia_pagamento`, aplica só se `pending` e evento não cancelado, e é no-op
     caso contrário.
   - Arquivos tocados: `app/catraca/features/pagamentos/webhook.py`,
     `app/catraca/features/pagamentos/rotas.py`.
   - Comando que comprova:
     ```
     REF=$(docker compose exec -T db psql -U catraca -d catraca -tAc \
       "select referencia_pagamento from ingressos where id='$T1';")
     curl -s -X POST "$WEB/internos/pagamentos/callback" -H 'Content-Type: application/json' \
       -d '{"referencia":"'$REF'","resultado":"declined"}' -o /dev/null -w '%{http_code}\n'
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select status from ingressos where id='$T1';"
     ```

4. **Implementar a validação de cartão `pagamentos.cliente.validar_cartao`.**
   - O que fazer: função pura que aceita só 16 dígitos numéricos (devolve os 16 dígitos; caso contrário
     `None`); exposta para F4 e F5 chamarem antes de criar ingresso.
   - Arquivos tocados: `app/catraca/features/pagamentos/cliente.py`.
   - Comando que comprova:
     ```
     docker compose exec -T app python3 -c "from catraca.features.pagamentos.cliente import validar_cartao as v; \
       assert v('4000000000000001') == '4000000000000001' and v('123') is None and v('400000000000000a') is None; print('ok')"
     ```

5. **Escrever os testes e rodar o gate.**
   - O que fazer: `tests/test_f3_pagamentos.py` com o gateway em modo rápido (`GATEWAY_SPEED=rapido`) para
     o round-trip, cobrindo os cinco finais, o callback idempotente (duas vezes) e o cartão curto.
   - Arquivos tocados: `tests/test_f3_pagamentos.py`.
   - Comando que comprova:
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f3_pagamentos.py && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] O gateway decide pelos finais 0001/0003 (aprova), 0002/0004 e outros (recusa) (F3-C1).
- [ ] O atraso padrão segue a tabela do brief e o modo padrão é `normal` (F3-C2).
- [ ] A compra é respondida sem esperar o gateway: ingresso `pending`, HTTP antes da decisão (F3-C3).
- [ ] Aprovado → `confirmed`; recusado → `declined` e a vaga volta (F3-C4).
- [ ] O callback é idempotente (F3-C5).
- [ ] Resposta tardia de evento cancelado não muda o status (F3-C6, onda 4 com F7).
- [ ] O modo padrão roda sem nenhuma chave real de pagamento (F3-C7).
- [ ] Cartão fora de 16 dígitos é rejeitado antes de criar ingresso (F3-C8).
- [ ] `docker compose --profile testes run --rm testes pytest -q /testes/test_f3_pagamentos.py` passa e
      `./scripts/gates.sh` passa na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra R06/F3-C3:** se `solicitar_cobranca` esperar o veredito, a compra (vitrine ou API) atrasa e a
  rajada de F4-C4 degrada.
- **Quebra X05:** se o callback não achar o ingresso (commit fora de ordem), o ingresso fica `pending`
  para sempre.
- **Quebra X13/F7:** se `aplicar_resultado` ignorar `eventos.status = 'cancelled'`, a resposta tardia
  confirma ingresso de evento cancelado.
- **Quebra F3-C5:** sem a checagem `status = 'pending'`, o callback aplicado duas vezes mexe no estado.
- **Quebra a API (F5):** se a validação de cartão mudar de módulo sem atualizar F4/F5, compras com cartão
  curto passam a criar ingresso.
