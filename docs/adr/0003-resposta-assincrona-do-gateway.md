# ADR 0003 — A resposta assíncrona do gateway: processo separado e callback

## Contexto

O brief exige que a compra **nasça pendente e seja respondida sem esperar o gateway**
(R06) e que o status mude depois, quando o gateway decide (R08). A tabela do gateway
simulado tem respostas de até 40 segundos. Se o produto esperasse essa resposta dentro
da requisição, a compra ficaria 40 segundos pendurada na tela do participante — e a
rajada de R07, que dispara 30 compras simultâneas, teria 30 requisições presas por meio
minuto.

Há um segundo problema, mais sutil: se o gateway fosse apenas uma função dentro do
produto ("dorme 3 s e devolve aprovado"), nada provaria que o produto aguenta *não*
estar esperando — que é justamente a regra.

## Opções consideradas

1. **`sleep` dentro da requisição de compra.** Simples e errado: viola R06 direto.
2. **Tarefa em segundo plano no próprio processo, com `asyncio.sleep`.** Cumpriria R06,
   mas o "gateway" continuaria sendo código do produto: não haveria rede, não haveria
   chamada que possa falhar, e a prova de assincronia seria uma asserção sobre o próprio
   código.
3. **Broker (Redis/RabbitMQ) + worker.** Resolveria com infraestrutura a mais; um
   broker não é exigido por nenhuma regra e adiciona um container que pode atrasar a
   subida.
4. **Serviço `gateway` separado no compose, com callback HTTP para o produto.** O produto
   pede a cobrança, o gateway responde na hora (aceite) e decide depois, chamando de
   volta.

## Decisão

**Serviço `gateway` separado no `docker compose`** (`gateway/`, FastAPI própria, porta
8099), com contrato interno:

- `POST /cobrancas` recebe `referencia`, `valor_centavos`, `final_cartao` e
  `callback_url`, decide pelo final do cartão, **responde `202` imediatamente** e agenda
  a decisão;
- quando o atraso passa, o gateway faz `POST` em `callback_url` com
  `{referencia, resultado}` — que no produto é `POST /internos/pagamentos/callback`;
- o produto só move o ingresso de `pending` para `confirmed` ou `declined` **quando
  recebe o callback** (F3, `aplicar_resultado`).

O produto nunca dorme, nunca espera e nunca decide pagamento. A vaidade de "simular o
gateway dentro de casa" foi descartada de propósito: com o gateway do outro lado da
rede, a assincronia é um fato observável, não uma promessa — dá para ver a compra
`pending`, ver a resposta `202` sair em milissegundos e ver o status mudar sozinho 3
segundos depois.

## Consequências

- A compra responde rápido **mesmo com o gateway lento**: com o cartão `0004` (recusa
  em 30–40 s), a compra continua sendo respondida em milissegundos e o ingresso fica
  `pending` até a recusa chegar.
- O callback precisa ser **idempotente** e **não pode ressuscitar ingresso de evento
  cancelado** — o gateway repete o callback se o produto estiver reiniciando, e R11 diz
  que resposta tardia não muda status. Isso está em
  `features/pagamentos/webhook.py:aplicar_resultado`, que só transiciona o que está
  `pending`.
- Se o produto estiver fora no instante do callback, o gateway repete algumas vezes; se
  ainda assim ninguém atender, o ingresso fica pendente até o cancelamento ou até o
  evento acabar. **Limitação declarada:** não há reconciliação posterior nem fila de
  reentrega durável — um gateway de verdade exigiria isso, e está fora do escopo do
  desafio (gateway real é fora de escopo).
- O modo rápido (`GATEWAY_SPEED=rapido`, usado só pelos gates) divide o atraso por 10 e
  **não muda nenhum veredicto**; o modo padrão, o do avaliador, é o da tabela do brief.
  Ver ADR 0005.
