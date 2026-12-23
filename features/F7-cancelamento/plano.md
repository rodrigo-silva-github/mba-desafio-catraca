# Plano — F7 Cancelamento do evento

## Pré-requisitos

- **Onda 1 na `main`:** F1 (transição `published → cancelled`, recusa de edição/republicação, R04) e F2
  (`exigir_evento_do_organizador`, R13). Especialmente: **F3** já aplica a blindagem dentro de
  `pagamentos.webhook.aplicar_resultado` (ignorar transição quando o evento está `cancelled`) — é a
  aresta E13.
- **Onda 2 na `main`:** F4 com ingressos (`pending`/`confirmed`) e `vagas_disponiveis` (zero em
  cancelado).
- **Ambiente:** `./scripts/up.sh`; organizador A e B da seed; um evento publicado **E3** com pelo menos
  um ingresso `confirmed` e um `pending`.
- **Modelo:** `eventos.status` aceita `cancelled`; `ingressos.status` aceita `refunded`/`cancelled`.

## Etapas

1. **Implementar `cancelar_evento` com a transição em massa numa transação.**
   - O que fazer: carregar o evento; exigir `status == 'published'`; conferir o dono; travar a linha do
     evento (`SELECT … FOR UPDATE`); `UPDATE` confirmed→refunded e pending→cancelled; setar o evento
     para `cancelled`; devolver o evento.
   - Arquivos tocados: `app/catraca/features/cancelamento/servico.py`.
   - Comando que comprova (banco):
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f7_cancelamento.py
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select status, count(*) from ingressos where evento_id='<E3>' group by status;"
     ```

2. **Expor o cancelamento na página de gestão com escopo de dono.**
   - O que fazer: rota `POST /organizador/eventos/{id}/cancelar` protegida por `exigir_organizador` +
     `exigir_evento_do_organizador`; botão visível só em evento `published`; após cancelar,
     re-renderizar sem ações de edição.
   - Arquivos tocados: `app/catraca/features/cancelamento/rotas.py`, `app/catraca/templates/organizador/_cancelamento.html`.
   - Comando que comprova:
     ```
     curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/cancelar" -w '\n%{http_code}\n'
     curl -s -b /tmp/catraca-f7-cookB.txt -X POST "$WEB/organizador/eventos/$E3/cancelar" -w '\n%{http_code}\n'   # recusa
     ```

3. **Garantir a irreversibilidade.**
   - O que fazer: confirmar que as rotas de edição/publicação (F1) recusam evento `cancelled`; o botão
     de editar some na página.
   - Arquivos tocados: `app/catraca/features/cancelamento/servico.py` (interação), `app/catraca/templates/organizador/_cancelamento.html`.
   - Comando que comprova:
     ```
     curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/editar" -d 'nome=novo' -w '\n%{http_code}\n'  # recusa
     curl -s -b /tmp/catraca-f7-cookA.txt -X POST "$WEB/organizador/eventos/$E3/publicar" -w '\n%{http_code}\n'               # recusa
     ```

4. **Verificar a blindagem da resposta tardia (E13) com F3.**
   - O que fazer: com uma compra de cartão `…0004` (recusa lenta, 30–40 s) pendente, cancelar o evento;
     aos 45 s conferir o status.
   - Arquivos tocados: nenhum novo (validação cruzada F3/F7).
   - Comando que comprova:
     ```
     curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T5" | jq -r '.status'   # cancelled
     ```

5. **Escrever os testes e rodar o gate.**
   - O que fazer: `tests/test_f7_cancelamento.py` cobrindo só `published`, transição exata (declined
     intocado), escopo de dono, irreversibilidade e disponibilidade zero.
   - Arquivos tocados: `tests/test_f7_cancelamento.py`.
   - Comando que comprova:
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f7_cancelamento.py && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] Só evento `published` é cancelado; `draft` é recusado (X11).
- [ ] Cancelar remove o evento da vitrine e da API; compra pela API responde `404 event_not_available`.
- [ ] Em ≤ 10 s, `confirmed → refunded` e `pending → cancelled`; `declined` não muda (X12).
- [ ] Compras tardias (`…0004`) continuam `cancelled` 45 s depois (X13).
- [ ] Cancelamento irreversível: editar e republicar são recusados.
- [ ] Só o organizador dono cancela; B recebe recusa e o evento de A segue publicado (X14).
- [ ] `vagas_disponiveis` = 0 (R05) e o painel mostra Estornados = confirmados de antes (X17, com F8).
- [ ] `docker compose --profile testes run --rm testes pytest -q /testes/test_f7_cancelamento.py` e
      `./scripts/gates.sh` passam na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra X13/F3-C6:** se a blindagem não estiver em `aplicar_resultado`, a resposta tardia do gateway
  reescreve o status e o cancelamento "não cola".
- **Quebra X17/F8-C3:** se os confirmados não virarem `refunded`, o painel mostra Estornados 0 e
  Confirmados > 0 num evento cancelado.
- **Quebra a corrida de vagas (F4-C4):** cancelar sem travar a linha do evento deixa uma compra
  simultânea criar um ingresso pós-transição.
- **Quebra F7-C1/X11:** permitir cancelar `draft` ou manter o evento na vitrine após cancelar.
- **Fura R13 (X14):** não conferir o dono deixa B cancelar o evento de A.
