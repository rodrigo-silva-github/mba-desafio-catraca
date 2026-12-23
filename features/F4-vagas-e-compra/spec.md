# Spec — F4 Vagas, compra na vitrine e Meus ingressos

## Escopo desta spec

Esta spec decide **como** a vaga é contada sob concorrência, como a compra de um ingresso nasce e é
respondida sem esperar o gateway, como a vitrine se comporta sem vaga, e como "Meus ingressos" é montado.
A decisão central é de R07: **vagas ocupadas são sempre derivadas** (`COUNT` de `pending`+`confirmed`),
nunca um contador, e a criação do ingresso acontece dentro de uma transação que **trava a linha do
evento** — o que serializa compras simultâneas. Não decide o formato do evento (F1), quem é o comprador
(F2) nem o veredito do gateway (F3): a spec fixa só o inventário e a superfície de compra.

## Decisões técnicas

1. **Vagas ocupadas são derivadas, nunca uma coluna contadora (PRD §10).**
   `vagas_ocupadas(conn, evento_id)` = `COUNT` de ingressos do evento com status `pending` ou
   `confirmed`. Por que: R05 define vagas ocupadas assim; um contador abriria a corrida de
   112 para 100. Alternativa descartada: `eventos.vagas_ocupadas int` decrementado a cada compra.

2. **`abrir_compra` roda numa transação que faz `SELECT … FROM eventos WHERE id=$1 FOR UPDATE` antes de
   contar e inserir.** O lock da linha do evento serializa as compras daquele evento; cada transação vê o
   estado já commitado das anteriores (R07/F4-C4). Alternativa descartada: contar sem lock — duas
   compras veem a mesma vaga livre.

3. **`vagas_disponiveis(conn, evento)` = `0` se o evento está `cancelled`; senão
   `max(0, evento.lotacao − vagas_ocupadas)`.** Por que: R05. Alternativa descartada: deixar negativo.

4. **A assinatura de `abrir_compra` é
   `abrir_compra(conn, *, evento_id, canal, comprador_email=None, comprador_usuario_id=None,
   final_cartao=None) -> ResultadoDaCompra`.** O `final_cartao` entra porque `abrir_compra` **é** o ponto
   único da compra: cria o ingresso pendente já com o final do cartão; o retorno é um
   `ResultadoDaCompra` (o ingresso e/ou o `erro`), o mesmo vocabulário que a API de parceiros publica.
   Alternativa descartada: devolver o ingresso direto e sinalizar erro por exceção — a vitrine e a API
   teriam de traduzir dois vocabulários.

5. **`abrir_compra` cria o ingresso e **não** fala com o gateway.** Ordem: iniciar tx →
   `SELECT … FOR UPDATE` do evento → checar status → contar vagas → `INSERT` ingresso `pending` com
   preço congelado e `referencia_pagamento` de `definir_referencia_da_cobranca()` → **commit**. Quem
   aciona `pagamentos.cliente.solicitar_cobranca(ingresso, evento)` é a rota que abriu a compra, logo
   após o commit. Por que: R06 (a compra é respondida sem esperar o gateway) e a corrida do callback (o
   atraso mínimo é 2 s, mas o ingresso tem de existir antes). Alternativa descartada: acionar o gateway
   dentro do lock.

6. **Ordem de erro dentro de `abrir_compra`: status do evento antes da contagem** —
   `ERRO_EVENTO_INDISPONIVEL` (não `published`) e só então `ERRO_ESGOTADO` (sem vaga). Por que: dá de
   graça a ordem `404` antes de `409` exigida por F5-C3, quando o corpo (422) já foi validado antes por
   Pydantic. Alternativa descartada: contar antes de checar status.

7. **O preço é congelado no ingresso no momento da compra: `preco_centavos = evento.preco_centavos`.**
   Mudar o preço do evento não reescreve o passado (R03/F4-C6). Alternativa descartada: ler o preço do
   evento na hora de exibir/contar.

8. **Código único por ingresso (`novo_codigo()`, 8 caracteres), com `ingressos.codigo` UNIQUE.** Em
   colisão, o `INSERT` é repetido com um novo código (retry limitado). Por que: R09; a unicidade é
   garantida pelo banco, não pela sorte. Alternativa descartada: sequencial previsível.

9. **Compra é de um ingresso por vez (R06).** Sem quantidade, sem carrinho. Alternativa descartada:
   aceitar `qtd > 1` — fora de escopo do brief.

10. **A vitrine (`GET /`) lista os eventos de `listar_eventos_publicos` (F1) com a disponibilidade de
    `vagas_disponiveis`; sem vaga, o cartão exibe `Ingressos esgotados` no lugar do botão** (F4-C3).
    A compra do participante é `POST /eventos/{id}/compras` (campo `cartao`), protegida por
    `exigir_participante` (F2). Alternativa descartada: compra sem login.

11. **Respostas da compra na vitrine:** cartão curto → `400` (re-render com erro, sem criar ingresso);
    sem vaga → `409` com `Ingressos esgotados`; sucesso → `303` para `/meus-ingressos`. Por que: casa
    com R07 ("Ingressos esgotados no lugar da compra ou como resposta à tentativa") e com F3-C8.
    Alternativa descartada: sempre `200` re-renderizando.

12. **"Meus ingressos" (`GET /meus-ingressos`) mostra evento, status (rótulo pt-BR) e código por
    ingresso do participante** (R09/F4-C1), lidos por `comprador_usuario_id`. Ingressos comprados pela API
    (sem conta) não aparecem aqui. Alternativa descartada: mostrar todos os ingressos.

## Interfaces

Assinaturas congeladas na seção 9 do PRD (interface `compra.inventario`). Comportamento de cada uma:

### Provê

- **`vagas_ocupadas(conn, evento_id) -> int`**
  - `COUNT` de ingressos do evento com status `pending` **ou** `confirmed` (R05). Sempre derivado.

- **`vagas_disponiveis(conn, evento) -> int`**
  - `0` se `evento.status == 'cancelled'`; senão `max(0, evento.lotacao − vagas_ocupadas(conn, evento.id))`
    (R05). É o `availableSeats` da vitrine e da API.

- **`abrir_compra(conn, *, evento_id, canal, comprador_email=None, comprador_usuario_id=None,
  final_cartao=None) -> ResultadoDaCompra`**
  - Trava a linha do evento (`SELECT … FOR UPDATE`), confere o status e conta as vagas **na mesma
    transação**; cria um ingresso `pending` com `id=novo_ingresso_id()`, `codigo=novo_codigo()` (único),
    `preco_centavos` = preço vigente do evento, `canal` (`web`/`partner`), `comprador_usuario_id` e/ou
    `comprador_email`, `final_cartao` (final do cartão) e `referencia_pagamento` de
    `definir_referencia_da_cobranca()`. Já ocupa uma vaga (é `pending`).
  - Devolve `ResultadoDaCompra(ingresso=…)`; em recusa, `ResultadoDaCompra(erro=ERRO_EVENTO_INDISPONIVEL)`
    (evento inexistente, em rascunho ou cancelado) ou `ResultadoDaCompra(erro=ERRO_ESGOTADO)` (sem vaga).
    Nada é gravado ao recusar.
  - **Não** fala com o gateway: quem aciona `solicitar_cobranca` é a rota.

- **`definir_referencia_da_cobranca() -> str`**
  - Referência única da cobrança (`cob_…`), gravada em `ingressos.referencia_pagamento`.

### Consome

- **`eventos.servico.carregar_evento(conn, evento_id) -> Evento | None`** — resolve o evento (F1, E02).
- **`contas.guardas.exigir_participante(request)`** — exigida na compra da vitrine e em "Meus ingressos"
  (F2, E03).
- **`pagamentos.cliente.validar_cartao(numero) -> str | None`** — chamada **antes** de `abrir_compra`
  (F3, F3-C8).
- **`pagamentos.cliente.solicitar_cobranca(ingresso, evento) -> None`** — acionada pela rota logo após o
  commit (F3, E04), com a referência já gravada em `ingressos.referencia_pagamento`.

## Modelo de dados

- **`ingressos`** (tabela própria da F4): `id text pk` (`tkt_…`), `codigo text not null unique`,
  `evento_id text not null references eventos(id)`, `status text not null default 'pending'`,
  `canal text not null` (`web`/`partner`), `comprador_usuario_id text null references usuarios(id)`
  (nulo nas compras da API), `comprador_email text null`, `preco_centavos integer not null` (**preço
  vigente** no momento da compra), `final_cartao text null`, `referencia_pagamento text unique null`,
  `check_in_em timestamptz null`, `resposta_do_gateway_em timestamptz`, `criado_em timestamptz`,
  `atualizado_em timestamptz`.
- **`eventos`** (leitura + lock): `id`, `status`, `lotacao`, `preco_centavos`.
- **Índices que importam:**
  - `ingressos(evento_id, status)` (`ingressos_evento_status`) — `vagas_ocupadas` conta por
    `(evento_id, status in ...)` e o cancelamento (F7) varre os mesmos.
  - `ingressos(codigo)` **único** (`ingressos_codigo_unico`) — R09.
  - `ingressos(referencia_pagamento)` **único** (`ingressos_referencia`) — caminho do callback (F3).
  - `ingressos(comprador_usuario_id)` (`ingressos_usuario`) — "Meus ingressos".
  - `eventos(id)` (pk) — o `SELECT … FOR UPDATE`.

## Riscos e armadilhas

- **Contar fora da transação/lock:** duas compras simultâneas veem a mesma vaga (F4-C4 falha; o bug dos
  112 para 100).
- **Lock do índice em vez da linha do evento:** `FOR UPDATE` tem de ser na linha de `eventos` (§10),
  senão a serialização não acontece.
- **Esquecer de liberar a vaga na recusa:** a liberação é "não contar `declined`" — se `vagas_ocupadas`
  incluir `declined`/`cancelled`/`refunded`, a recusa não libera (F4-C2, X12).
- **Congelar o preço depois:** gravar o preço do evento na exibição e não na compra (quebra F4-C6/F8-C2).
- **Acionar a cobrança dentro do lock:** segura a linha durante I/O e serializa até o gateway responder.
- **Assinatura de `abrir_compra` sem `final_cartao`:** a F5 e a vitrine chamam sem o cartão e o gateway
  não decide — corrigir na PR de alicerce, se necessário (delta documentado).
- **Código sem `unique`:** dois ingressos com o mesmo código (R09) e o check-in aceita o errado.
- **`vagas_disponiveis` negativa:** exibir `-1` na vitrine; usar `max(0, …)`.
- **"Meus ingressos" lendo todos os ingressos:** mostra a lista de outro participante (X03).

## Regras do brief cobertas

R05 (vagas ocupadas = pendentes + confirmados; disponíveis = lotação − ocupadas, zero se cancelado),
R06 (um ingresso por compra, nasce pendente, já ocupa vaga, respondida sem esperar o gateway), R07 (sem
vaga a compra é recusada; "Ingressos esgotados"/`sold_out`; lotação nunca estourada), R08 (recusa libera
a vaga — via contagem derivada), R09 (código único; "Meus ingressos" mostra evento, status e código).
