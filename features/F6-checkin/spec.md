# Spec — F6 Check-in

## Escopo desta spec

Esta spec decide como o organizador faz o check-in de um ingresso a partir da página de gestão do
evento: a assinatura de `registrar_check_in`, a **ordem exata** da lista de situações de R10, o que é
gravado (o campo `check_in_em`, nunca o `status`), e como a mensagem é produzida e devolvida para
que possa ser testada tanto por unidade quanto pelo efeito na tela. Não decide o que a feature faz
(PRD): decide a máquina de decisão das cinco mensagens e o ponto de escrita no banco.

## Decisões técnicas

1. **`registrar_check_in` devolve a mensagem (a string exata), não um booleano.** Por que: a lista de
   R10 é uma função pura código→mensagem, testável sem HTTP; a rota de gestão só renderiza a string.
   Alternativa descartada: devolver `True/False` e montar o texto na view (espalharia a regra).

2. **A lista de R10 é uma sequência ordenada de `(condição, mensagem)` avaliada de cima para baixo,
   a primeira verdadeira vence.** Ordem fixa:
   1. código não existe **ou** é de outro evento → `Ingresso inválido para este evento`;
   2. evento cancelado → `Evento cancelado`;
   3. ingresso não `confirmed` → `Ingresso não confirmado`;
   4. ingresso já com check-in → `Ingresso já utilizado`;
   5. caso contrário → `Entrada liberada`.
   Por que: R10 diz "a primeira situação verdadeira, seguindo a ordem".

3. **O lookup do código é por `(evento_id, codigo)`.** Por que: é o que faz um código de outro evento
   cair no ramo 1 (inválido) em vez de ser aceito — o código sozinho é único, mas o check-in é no
   contexto do evento da página.

4. **O check-in grava `ingressos.check_in_em` (timestamp) e não toca em `status`.** Por que: o PRD §3
   declara que ter passado pelo check-in "não é status". O status permanece `confirmed`.

5. **Só `confirmed` libera entrada.** `pending`/`declined`/`cancelled`/`refunded` → ramo 3. Por que:
   R10 fala em "não está confirmado".

6. **Idempotência por leitura de `check_in_em`:** o segundo check-in do mesmo código cai no ramo 4 e
   **não** sobrescreve o timestamp. Por que: R10/F6-C3 — o mesmo código não libera duas vezes.

7. **Evento cancelado esconde o campo de check-in na página**, mostrando `Evento cancelado` no lugar.
   A função mantém o ramo 2 para o caso de o campo continuar disponível. Por que: R10 permite as duas
   formas; esconder reduz a superfície de erro. A escolha fica registrada aqui para o avaliador.

8. **O check-in é escopado ao organizador dono do evento** via `exigir_evento_do_organizador` (F2).
   Por que: E10/R13 — o organizador B não faz check-in no evento de A.

9. **A rota é um `POST` de formulário na página de gestão** com campo `codigo`; a resposta redireciona
   com `303` para a mesma página de gestão, com a mensagem no parâmetro `?checkin=<mensagem>`. Sem AJAX
   (PRD §8: sem tempo real).

## Interfaces

### Provê (assinatura congelada da seção 9)

- `POST /organizador/eventos/{evento_id}/check-in` — rota do organizador dono, campo de formulário
  `codigo`; responde `303` para `/organizador/eventos/{evento_id}?checkin=<mensagem>` com a mensagem de
  R10.
- `checkin.servico.registrar_check_in(conn, evento_id, codigo) -> str`
  - **Parâmetros:** `conn` (conexão/transação), `evento_id` (id do evento da página), `codigo` (o
    código digitado pelo organizador, tratado como string; espaços em branco aparados).
  - **Retorno:** sempre uma das cinco strings exatas de R10.
  - **Erros:** nenhum previsto — código inexistente é situação normal que devolve
    `Ingresso inválido para este evento` (não levanta exceção).
  - **Efeito colateral:** quando a mensagem é `Entrada liberada`, grava `check_in_em = now()` no
    ingresso daquele `(evento_id, codigo)`.

### Consome (assinaturas congeladas da seção 9)

- `eventos.servico.carregar_evento(conn, evento_id) -> Evento | None` — dá o `status` do evento (ramo
  2) e é o evento do escopo.
- `contas.guardas.exigir_organizador` e `contas.guardas.exigir_evento_do_organizador` — garantem que só
  o dono chega à rota (E10). A busca do ingresso por `(evento_id, codigo)` é a leitura de `ingressos`.

## Modelo de dados

- `ingressos`: lê `id`, `evento_id`, `codigo`, `status`, `check_in_em`; **escreve** `check_in_em`.
  Não altera `status`.
- `eventos`: lê `status` (para o ramo 2).

Índices que importam:

- `ingressos.codigo` único + o filtro por `evento_id`: o lookup é `WHERE evento_id = :e AND codigo = :c`.
- Índice de apoio em `ingressos(evento_id)`.

## Riscos e armadilhas

- **Ordem da lista trocada:** testar "já utilizado" antes de "não confirmado" faria um `pending` que
  nunca foi usado responder a mensagem errada; a ordem de R10 é rígida.
- **Marcar check-in em ingresso não confirmado:** o ramo 3 precisa vir **antes** de qualquer escrita.
- **Reescrever o timestamp no segundo check-in:** quebra F6-C3 e a contagem de Check-ins (deve
  continuar 1).
- **Tratar `check_in_em` como status / criar um status `used`:** viola o modelo canônico do PRD.
- **Escopo faltando:** sem `exigir_evento_do_organizador`, o organizador B faz check-in no evento de A
  (fura X10/R13).
- **Lookup só por `codigo` sem o `evento_id`:** aceitaria o código de outro evento (fura X09).

## Regras do brief cobertas

R09 (o código é o usado no check-in), R10 (a lista ordenada de mensagens e o check-in do ingresso).
