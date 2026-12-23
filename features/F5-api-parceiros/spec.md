# Spec — F5 API de parceiros

## Escopo desta spec

Esta spec decide como as três rotas de contrato fixo da API de parceiros
(`GET /api/partner/events`, `POST /api/partner/events/{evento_id}/purchases`,
`GET /api/partner/tickets/{ticket_id}`) são servidas pelo **mesmo processo web** do produto, sob o
prefixo `/api/partner`; como a autenticação por `X-Api-Key` é aplicada; como a compra pela API reusa
o inventário transacional da F4 sem duplicar a regra de vagas; e qual é a **ordem de validação dos
erros**. Não decide o que a feature faz (isso é o PRD): decide os nomes de campo JSON, os status
HTTP, o envelope de erro e o ponto exato em que cada validação roda.

## Decisões técnicas

1. **Rotas montadas no mesmo app FastAPI, sob `/api/partner`.** Por que: o PRD §8 fixa `$WEB` e `$API`
   no mesmo host; separar exigiria um segundo serviço sem nenhuma regra que o justifique.
   Alternativa descartada: um serviço/container só para a API.

2. **Autenticação por dependência `Depends(exigir_chave)` em cada rota.** A dependência lê
   `X-Api-Key` e compara com a chave do ambiente; ausente ou diferente → levanta 401 com
   `{"error":"unauthorized"}`. Por que: como dependência, ela roda **antes** do corpo e antes de
   qualquer acesso ao banco, o que dá a ordem `401` primeiro de graça. Alternativa descartada:
   middleware global (dificultaria isolar a API e dar 401 só nas rotas certas).

3. **Chave vinda de variável de ambiente `PARTNER_API_KEY`**, a mesma documentada no README e usada
   pela seed. Alternativa descartada: tabela de chaves/tokens (fora de escopo — o brief só exige uma
   chave estática).

4. **Ordem de validação fixa `401 → 422 → 404 → 409`.** Auth na dependência; o corpo é validado por um
   modelo Pydantic (`CompraRequest`) que roda depois da dependência (portanto 422 antes de qualquer
   query); só então o handler resolve o evento (404) e só então tenta ocupar a vaga (409). Por que:
   é o contrato do brief e a ordem estrita; um corpo inválido para um evento inexistente devolve
   `422`, não `404`. Alternativa descartada: checar evento antes do corpo.

5. **A criação de ingresso é sempre `compra.inventario.abrir_compra` (F4).** A API nunca insere em
   `ingressos` por conta própria. Por que: a garantia de R07 (`SELECT … FOR UPDATE` na linha do evento,
   PRD §10) vive em `abrir_compra`; duplicar a inserção reabriria a corrida. Alternativa descartada:
   rota de compra própria com INSERT direto.

6. **`availableSeats` é sempre derivado** por `compra.inventario.vagas_disponiveis(conn, evento)`;
   nunca uma coluna cacheada. Por que: R05 define vagas disponíveis como lotação − (pendentes +
   confirmados), zero se cancelado.

7. **`404 event_not_available` é unificado** para evento inexistente, em `draft` ou `cancelled`.
   Por que: R02 só deixa evento publicado e não cancelado aceitar compra; unificar não vaza o estado
   interno e casa com o contrato fixo.

8. **Corpo inválido cobre três casos, todos `422 invalid_request`:** campo faltando, e-mail mal
   formado (a mesma regra de `contas.servico.email_valido`) e cartão sem 16 dígitos. Por que: o brief lista
   exatamente estes três como `invalid_request`.

9. **A compra pela API não cria nem vincula conta de participante.** `buyerEmail` é gravado no
   ingresso como dado da compra, mas o ingresso não tem `comprador_usuario_id`. Por que: o brief diz que compras
   pela API "não ficam vinculadas a contas de participante". Alternativa descartada: criar um
   participante a partir do e-mail.

10. **A compra responde `202` (não `201`).** Por que: o ingresso nasce `pending` e a resposta sai
    antes da decisão do gateway (R06); `202 Accepted` é o status que o contrato fixo exige.

11. **Datas em ISO 8601 com offset** no campo `startsAt` (ex.: `2026-12-05T21:00:00-03:00`). Por que:
    é o formato do exemplo do brief; o instante é guardado em UTC (PRD §8).

12. **Erros no envelope `{"error": "<código>"}`** com o texto exato do brief: `unauthorized`,
    `invalid_request`, `event_not_available`, `sold_out`, `ticket_not_found`. Sem campo extra.

## Interfaces

A seção 9 do PRD não congela uma assinatura Python para F5 — o que F5 **provê** é o contrato HTTP
fixo. O que F5 **consome** está congelado e é reusado exatamente como abaixo.

### Provê (contrato HTTP fixo)

- `GET /api/partner/events` — header `X-Api-Key` obrigatório. Retorna `200` com um **array** de
  objetos `{id, name, startsAt, priceCents, availableSeats}`. Só eventos `published` e não
  `cancelled`. `availableSeats` = `vagas_disponiveis`. Sem chave/inválida → `401`.
- `POST /api/partner/events/{evento_id}/purchases` — corpo JSON
  `{"buyerEmail": str, "cardNumber": str}`. `200`→`202` `{ticketId, code, status:"pending"}`.
  422 `invalid_request` / 404 `event_not_available` / 409 `sold_out` / 401 `unauthorized`, nesta ordem.
- `GET /api/partner/tickets/{ticket_id}` — `200` `{ticketId, code, eventId, status, checkedIn}`;
  inexistente → `404 ticket_not_found`; sem chave → `401 unauthorized`.

### Consome (assinaturas congeladas da seção 9)

- `eventos.servico.listar_eventos_publicos` — provê a lista de eventos `published` e não cancelados,
  com `id`, `nome`, `inicio`, `preco_centavos` e `lotacao`. A API filtra/normaliza para o JSON.
- `eventos.servico.carregar_evento(conn, evento_id) -> Evento | None` — resolve o evento do path;
  `None` quando não existe.
- `compra.inventario.vagas_disponiveis(conn, evento) -> int` — número de vagas de R05; zero se o
  evento está cancelado.
- `compra.inventario.abrir_compra(conn, *, evento_id, canal, comprador_email=None, comprador_usuario_id=None, final_cartao=None) -> ResultadoDaCompra` — cria o
  ingresso `pending` já ocupando vaga, sob `SELECT … FOR UPDATE`. Quando não há vaga, o campo `erro`
  é `ERRO_ESGOTADO` (`sold_out`), que a rota traduz para `409 sold_out`.
- `contas.servico.email_valido(email) -> bool` — a regra de e-mail bem formado, a mesma usada por
  `buyerEmail` (F2).

## Modelo de dados

Tabelas tocadas (somente leitura/pela F4 na escrita):

- `eventos`: lê `id`, `status`, `nome`, `inicio`, `lotacao`, `preco_centavos`.
- `ingressos`: lê `id`, `evento_id`, `codigo`, `status`, `check_in_em`, `preco_centavos`,
  `comprador_email`; a escrita é feita por `abrir_compra` (F4).

Índices que importam:

- `eventos(status)` — a listagem filtra por `status = 'published'`.
- `ingressos.codigo` **único** — a unicidade de R09 é do banco (retry em colisão de código).
- `ingressos(evento_id)` — usado por `vagas_disponiveis`.

## Riscos e armadilhas

- **Ordem de validação invertida:** checar evento antes de validar o corpo devolve `404` onde o
  brief exige `422`. A validação do corpo tem de vir antes de any query.
- **401 só em uma rota:** se a dependência não for aplicada nas três, uma delas passa sem chave.
- **`availableSeats` contando `declined`/`cancelled`/`refunded`:** só `pending`+`confirmed` ocupam.
- **Inserir ingresso fora de `abrir_compra`:** reintroduz a corrida que F4-C4 mede.
- **Devolver `201` na compra:** o contrato fixo é `202`.
- **Serializar `inicio` sem offset** ou como número — o avaliador espera string ISO com offset.
- **Vazar o estado do evento** no 404 (diferenciar rascunho de inexistente) quebra o contrato.

## Regras do brief cobertas

R02 (só publicado e não cancelado aparece e aceita compra), R05 (vagas ocupadas/disponíveis,
`availableSeats`), R06 (compra nasce pendente, respondida sem esperar o gateway), R07 (recusa por
`409 sold_out` sem estourar a lotação), R09 (consulta do ingresso por código/status/`checkedIn`).
