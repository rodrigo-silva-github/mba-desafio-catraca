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
   `vagas_ocupadas(conn, evento)` = `COUNT(tickets WHERE event_id = evento.id AND status IN
   ('pending','confirmed'))`. Por que: R05 define vagas ocupadas assim; um contador abriria a corrida de
   112 para 100. Alternativa descartada: `events.vagas_ocupadas int` decrementado a cada compra.

2. **`abrir_compra` roda numa transação que faz `SELECT … FROM events WHERE id=$1 FOR UPDATE` antes de
   contar e inserir.** O lock da linha do evento serializa as compras daquele evento; cada transação vê o
   estado já commitado das anteriores (R07/F4-C4). Alternativa descartada: contar sem lock — duas
   compras veem a mesma vaga livre.

3. **`vagas_disponiveis(conn, evento)` = `0` se o evento está `cancelled`; senão
   `max(0, capacity − vagas_ocupadas)`.** Por que: R05. Alternativa descartada: deixar negativo.

4. **A assinatura de `abrir_compra` é
   `abrir_compra(conn, evento, price_cents, comprador_id=None, buyer_email=None, card_number=None) ->
   Ingresso`.** O `card_number` entra porque `abrir_compra` **é** o ponto único da compra: cria o
   ingresso pendente e aciona a cobrança (decisão 5). Isso amplia a assinatura mínima que a F5 supôs
   (`…, buyer_email=None`); a F5 precisa passar `card_number` (ver Riscos). Alternativa descartada:
   deixar a cobrança a cargo de cada chamador — a vitrine e a API duplicariam a chamada e um dos caminhos
   esqueceria (quebraria X04).

5. **`abrir_compra` commita o ingresso e **depois** chama `pagamentos.cliente.solicitar_cobranca`,
   gravando `charge_ref`.** Ordem: iniciar tx → `SELECT … FOR UPDATE` do evento → checar status →
   contar vagas → `INSERT` ingresso `pending` → **commit** → `solicitar_cobranca(ingresso, evento)` →
   `UPDATE tickets.charge_ref` → commit. Por que: R06 (a compra é respondida sem esperar o gateway) e a
   corrida do callback (o atraso mínimo é 2 s, mas o ingresso tem de existir antes). Alternativa
   descartada: acionar o gateway dentro do lock.

6. **Ordem de erro dentro de `abrir_compra`: status do evento antes da contagem** —
   `EventoIndisponivel` (não `published`) e só então `Esgotado` (sem vaga). Por que: dá de graça a ordem
   `404` antes de `409` exigida por F5-C3, quando o corpo (422) já foi validado antes por Pydantic.
   Alternativa descartada: contar antes de checar status.

7. **O preço é congelado no ingresso no momento da compra: `price_cents = evento.price_cents`.**
   Mudar o preço do evento não reescreve o passado (R03/F4-C6). Alternativa descartada: ler o preço do
   evento na hora de exibir/contar.

8. **Código único por ingresso (`novo_codigo()`, 8 caracteres), com `tickets.code` UNIQUE.** Em colisão,
   o `INSERT` é repetido com um novo código (retry limitado). Por que: R09; a unicidade é garantida pelo
   banco, não pela sorte. Alternativa descartada: sequencial previsível.

9. **Compra é de um ingresso por vez (R06).** Sem quantidade, sem carrinho. Alternativa descartada:
   aceitar `qtd > 1` — fora de escopo do brief.

10. **A vitrine (`GET /`) lista os eventos de `listar_eventos_publicos` (F1) com a disponibilidade de
    `vagas_disponiveis`; sem vaga, o cartão exibe `Ingressos esgotados` no lugar do botão** (F4-C3).
    A compra do participante é `POST /eventos/{id}/comprar` (campo `cartao`), protegida por
    `exigir_participante` (F2). Alternativa descartada: compra sem login.

11. **Respostas da compra na vitrine:** cartão curto → `400` (re-render com erro, sem criar ingresso);
    sem vaga → `409` com `Ingressos esgotados`; sucesso → `302` para `/meus-ingressos`. Por que: casa
    com R07 ("Influxos esgotados no lugar da compra ou como resposta à tentativa") e com F3-C8.
    Alternativa descartada: sempre `200` re-renderizando.

12. **"Meus ingressos" (`GET /meus-ingressos`) mostra evento, status (rótulo pt-BR) e código por
    ingresso do participante** (R09/F4-C1), lidos por `comprador_id`. Ingressos comprados pela API
    (sem conta) não aparecem aqui. Alternativa descartada: mostrar todos os ingressos.

## Interfaces

Assinaturas congeladas na seção 9 do PRD (interface `compra.inventario`). Comportamento de cada uma:

### Provê

- **`vagas_ocupadas(conn, evento) -> int`**
  - `COUNT` de ingressos do evento com status `pending` **ou** `confirmed` (R05). Sempre derivado.

- **`vagas_disponiveis(conn, evento) -> int`**
  - `0` se `evento.status == 'cancelled'`; senão `max(0, evento.capacity − vagas_ocupadas(conn, evento))`
    (R05). É o `availableSeats` da vitrine e da API.

- **`abrir_compra(conn, evento, price_cents, comprador_id=None, buyer_email=None, card_number=None) ->
  Ingresso`**
  - Cria um ingresso `pending` com `id=novo_ingresso_id()`, `code=novo_codigo()` (único),
    `price_cents` recebido, `comprador_id` e/ou `buyer_email` e `card_last4` de `card_number`; já ocupa
    vaga (é `pending`); aciona `solicitar_cobranca` (F3) e grava `charge_ref`.
  - Erros: `EventoIndisponivel` se o evento não está `published` (ou está `cancelled`); `Esgotado` se
    `vagas_disponiveis == 0`. Nada é gravado ao levantar.
  - Concorrência: sob `SELECT … FOR UPDATE` da linha do evento (decisão 2).

### Consome

- **`eventos.servico.carregar_evento(conn, evento_id) -> Evento | None`** — resolve o evento (F1, E02).
- **`contas.guardas.exigir_participante`** — exigida na compra da vitrine e em "Meus ingressos" (F2, E03).
- **`pagamentos.cartao.validar_numero_cartao(card) -> bool`** — chamada **antes** de `abrir_compra`
  (F3, F3-C8).
- **`pagamentos.cliente.solicitar_cobranca(ingresso, evento) -> str`** — acionada por `abrir_compra` logo
  após o commit (F3, E04), devolvendo a referência gravada em `charge_ref`.

## Modelo de dados

- **`tickets`** (tabela própria da F4): `id text pk` (`tkt_…`), `code text not null unique`,
  `event_id text not null references events(id)`, `comprador_id text null references users(id)` (nulo nas
  compras da API), `buyer_email text null`, `price_cents int not null` (**preço vigente** no momento da
  compra), `status text not null default 'pending'`, `card_last4 text null`, `charge_ref text unique null`,
  `checked_in_at timestamptz null`, `created_at timestamptz`, `updated_at timestamptz`.
- **`events`** (leitura + lock): `id`, `status`, `capacity`, `price_cents`.
- **Índices que importam:**
  - `tickets(event_id, status)` — `vagas_ocupadas` conta por `(event_id, status in ...)` e o cancelamento
    (F7) varre os mesmos.
  - `tickets(code)` **único** — R09.
  - `tickets(charge_ref)` **único** — caminho do callback (F3).
  - `tickets(comprador_id)` — "Meus ingressos".
  - `events(id)` (pk) — o `SELECT … FOR UPDATE`.

## Riscos e armadilhas

- **Contar fora da transação/lock:** duas compras simultâneas veem a mesma vaga (F4-C4 falha; o bug dos
  112 para 100).
- **Lock do índice em vez da linha do evento:** `FOR UPDATE` tem de ser na linha de `events` (§10),
  senão a serialização não acontece.
- **Esquecer de liberar a vaga na recusa:** a liberação é "não contar `declined`" — se `vagas_ocupadas`
  incluir `declined`/`cancelled`/`refunded`, a recusa não libera (F4-C2, X12).
- **Congelar o preço depois:** gravar o preço do evento na exibição e não na compra (quebra F4-C6/F8-C2).
- **Acionar a cobrança dentro do lock:** segura a linha durante I/O e serializa até o gateway responder.
- **Assinatura de `abrir_compra` sem `card_number`:** a F5 e a vitrine chamam sem o cartão e o gateway não
  decide — corrigir na PR de alicerce, se necessário (delta documentado).
- **Código sem `unique`:** dois ingressos com o mesmo código (R09) e o check-in aceita o errado.
- **`vagas_disponiveis` negativa:** exibir `-1` na vitrine; usar `max(0, …)`.
- **"Meus ingressos" lendo todos os ingressos:** mostra a lista de outro participante (X03).

## Regras do brief cobertas

R05 (vagas ocupadas = pendentes + confirmados; disponíveis = lotação − ocupadas, zero se cancelado),
R06 (um ingresso por compra, nasce pendente, já ocupa vaga, respondida sem esperar o gateway), R07 (sem
vaga a compra é recusada; "Ingressos esgotados"/`sold_out`; lotação nunca estourada), R08 (recusa libera
a vaga — via contagem derivada), R09 (código único; "Meus ingressos" mostra evento, status e código).
