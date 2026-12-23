# Spec — F3 Pagamentos

## Escopo desta spec

Esta spec decide **como** a cobrança sai do produto e como o resultado volta, sem o produto nunca
esperar o gateway. Decide: o gateway simulado como serviço próprio (contrato de requisição e callback),
a assinatura real de `solicitar_cobranca`/`aplicar_resultado`, onde a validação de cartão roda (antes de
criar ingresso), o vocabulário de `resultado`, e as duas garantias que sustentam R06/R08/R11 — responder
ao cliente antes da decisão e **idempotência com blindagem** contra resposta tardia de evento cancelado.
Não decide como o ingresso é criado nem como a vaga é contada (F4); apenas recebe o ingresso pendente e o
resolve.

## Decisões técnicas

1. **O gateway simulado é um serviço próprio (container `gateway`, porta 8099), falado por HTTP.** O
   produto o aciona em `GATEWAY_URL` (`http://gateway:8099`). Por que: o `compose.yaml` já o define como
   serviço; separá-lo deixa o produto responder na hora (R06) e o atraso rodar fora do processo do
   produto. Alternativa descartada: `time.sleep` dentro do processo do produto — bloquearia a resposta.

2. **`solicitar_cobranca(ingresso, evento)` faz `POST {GATEWAY_URL}/cobrancas` e retorna a referência.**
   Corpo: `{"referencia", "final_cartao", "valor_cents", "callback_url"}`. O gateway responde `202`
   imediatamente e **agenda** o callback depois do atraso. Por que: a compra é respondida sem esperar
   (R06/F3-C3). Alternativa descartada: chamada síncrona que devolve o veredito.

3. **A referência de cobrança é gerada pelo produto (`cob_…`) e gravada em `tickets.charge_ref`
   (única).** Por que: E04 pede "ingresso pending + referência de cobrança"; o callback identifica o
   ingresso por essa referência. Alternativa descartada: reusar o id do ingresso como referência (misturaria
   os dois vocabulários).

4. **Callback em `POST {URL_PUBLICA}/pagamentos/callback`**, corpo
   `{"referencia": "cob_…", "resultado": "approved" | "declined"}`. O handler chama
   `aplicar_resultado(conn, referencia, resultado)`. Por que: PRD §8 — sem fila nem broker, a resposta
   assíncrona é um callback HTTP para o próprio produto. Alternativa descartada: broker/fila.

5. **`resultado ∈ {"approved","declined"}`; o mapeamento para o status do ingresso é interno:**
   `approved → confirmed`, `declined → declined`. Por que: o vocabulário do gateway (aprovado/recusado)
   não é o do ingresso (`confirmed`/`declined`); traduzir num único ponto evita que cada chamador repita
   a regra. Alternativa descartada: o callback já mandar o status do ingresso.

6. **`aplicar_resultado` roda numa transação, com `SELECT … WHERE charge_ref=$1 FOR UPDATE`.** Aplica a
   transição **só se** o ingresso está `pending` **e** o evento **não** está `cancelled`; caso contrário é
   no-op. Por que: F3-C5 (idempotência — a 2ª aplicação não muda nada) e F3-C6/X13 (resposta tardia de
   evento cancelado não ressuscita ingresso — R11). Alternativa descartada: aplicar sempre pelo último
   resultado recebido.

7. **Validação de cartão em `pagamentos.cartao.validar_numero_cartao(card) -> bool`** (16 dígitos
   numéricos). A vitrine (F4) e a API (F5) chamam essa função **antes** de `abrir_compra`, para que um
   cartão curto nunca crie ingresso (F3-C8). Alternativa descartada: validar dentro de `abrir_compra`
   (misturaria pagamento com inventário).

8. **O produto decide pelo final do cartão só para o modo simulado; nenhuma chave real é usada.**
   `GATEWAY_SPEED=normal` (padrão do avaliador) usa os atrasos da tabela do brief; `rapido` encurta os
   atrasos ~10× para os gates, com os **mesmos veredictos**. Alternativa descartada: depender de provedor
   externo (fora de escopo).

9. **Nada de PAN persistido.** O produto guarda apenas `card_last4` no ingresso; o número completo existe
   só no corpo da requisição de compra e no acionamento do gateway. Por que: minimiza dado sensível; o
   final do cartão basta para decidir e para a auditoria.

10. **Falha ao acionar o gateway não derruba a compra.** Se `POST /cobrancas` falhar, o ingresso fica
    `pending` e o erro é registrado; não se marca `declined` sem o gateway decidir. Por que: R06 — a
    venda nasce pendente; o resultado é do gateway. (Risco registrado abaixo.)

## Interfaces

Assinaturas congeladas na seção 9 do PRD. Comportamento de cada uma:

### Provê

- **`pagamentos.cliente.solicitar_cobranca(ingresso, evento) -> str`**
  - Envia ao gateway uma cobrança de `ingresso.price_cents` com o final do cartão de
    `ingresso.card_last4` e o `callback_url`; devolve a referência (`cob_…`). **Não espera** o veredito.
  - Efeito colateral: o produto grava a referência em `tickets.charge_ref` do ingresso.
  - Erros: levanta `GatewayIndisponivel` se o serviço não responder; nesse caso o ingresso permanece
    `pending`.

- **`pagamentos.webhook.aplicar_resultado(conn, referencia, resultado) -> Ingresso | None`**
  - `referencia` é o `charge_ref`; `resultado ∈ {"approved","declined"}`.
  - Se o ingresso da referência está `pending` **e** o evento não está `cancelled`: aplica
    `approved → confirmed`, `declined → declined` (R08). Devolve o ingresso atualizado.
  - Idempotente: ingresso já resolvido (não `pending`) ou evento `cancelled` → no-op, devolve o estado
    atual (F3-C5, F3-C6). Referência desconhecida → `None`.

- **`pagamentos.cartao.validar_numero_cartao(card: str) -> bool`**
  - `True` só se `card` tem 16 dígitos numéricos (F3-C8). Função pura, sem I/O.

- **`POST /pagamentos/callback`** (rota interna, não é API de parceiro) — recebe
  `{"referencia","resultado"}` e delega a `aplicar_resultado`. Responde `204`/`200` mesmo em no-op.

### Consome

- **ingresso `pending` + referência de cobrança** criados por F4 (`compra.inventario.abrir_compra`), que
  preenche `card_last4` e chama `solicitar_cobranca` (E04).
- **estado `cancelled` do evento** de F1/F7 (E13) — lido por `aplicar_resultado` para blindar R11.

## Modelo de dados

- **`tickets`** (colunas usadas/escritas): `id`, `event_id`, `price_cents`, `status`, `card_last4 text`
  (guardado por F4 na criação), `charge_ref text unique`, `updated_at`.
- **`events`** (leitura): `status` — `cancelled` bloqueia a aplicação do resultado.
- **Índices que importam:** `tickets(charge_ref)` **único** — o caminho quente do callback é achar o
  ingresso pela referência.
- Tabela própria de `pagamentos`: nenhuma. O gateway simulado é sem estado (decide e agenda na hora).

## Riscos e armadilhas

- **Callback chegando antes do commit do ingresso:** se `abrir_compra` não commitar antes de acionar o
  gateway, o callback de um cartão rápido pode não achar o ingresso. O atraso mínimo (2 s) dá folga, mas
  a ordem "commit → solicitar_cobranca" é obrigatória.
- **Idempotência faltando:** reprocessar o mesmo callback confirma/recusa duas vezes e pode mexer em
  contagens (F3-C5).
- **Aplicar em evento cancelado:** a resposta tardia ressuscita ingresso `cancelled` (quebra X13/R11).
- **`resultado` tratado como status do ingresso:** um callback com `"declined"` como resultado não é o
  status — o mapeamento é interno (decisão 5).
- **Esperar o gateway:** responder à compra só depois do veredito quebra F3-C3 e pode travar a rajada
  de F4-C4.
- **`charge_ref` sem `unique`:** dois ingressos com a mesma referência e o callback aplica no errado.
- **Modo rápido virando padrão:** os gates encurtam o atraso, mas o modo padrão do avaliador tem de ser
  `normal`.

## Regras do brief cobertas

R06 (compra nasce pendente e é respondida sem esperar o gateway), R08 (aprovado → confirmado; recusado →
recusado e a vaga é liberada), R11 (resposta do gateway que chega depois do cancelamento não muda o
status).
