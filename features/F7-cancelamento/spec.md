# Spec — F7 Cancelamento do evento

## Escopo desta spec

Esta spec decide como o cancelamento irreversível de um evento publicado é executado: a assinatura de
`cancelar_evento`, a transição **em massa** dos ingressos na mesma transação
(`confirmed → refunded`, `pending → cancelled`, e os já `declined` intocados), a blindagem contra a
resposta tardia do gateway, o efeito de disponibilidade zero e a irreversibilidade (não editar nem
republicar). Não decide o que a feature faz (PRD): decide a ordem de escrita, o escopo e onde a
blindagem de R11 mora.

## Decisões técnicas

1. **`cancelar_evento(conn, evento_id, organizador_id) -> Evento` faz tudo numa transação.** Por que:
   R11 exige coerência entre o status do evento e os dos ingressos; se o evento vira `cancelled` e os
   ingressos não, um comprador fica preso. Alternativa descartada: cancelar o evento e disparar um job
   para os ingressos (a janela de 10 s e a atomicidade ficam frágeis).

2. **Só `published` pode ser cancelado; `draft` é recusado.** Por que: R11/PRD §X11 — só evento
   publicado se cancela. A checagem vem antes de qualquer escrita.

3. **Transição em massa por `UPDATE` condicional por status:**
   `UPDATE ingressos SET status='refunded' WHERE evento_id=:e AND status='confirmed'`;
   `UPDATE ingressos SET status='cancelled' WHERE evento_id=:e AND status='pending'`. Por que: cada status
   tem seu destino; os `declined` (e `cancelled`/`refunded` preexistentes) **não** entram em nenhum —
   R11/X12.

4. **A transição acontece no próprio request (síncrona), dentro dos 10 s.** Por que: R11 diz "em até
   10 segundos"; fazer no request dá latência ~0 e não exige job. Alternativa descartada: job/cron.

5. **Trava a linha do evento (`SELECT … FOR UPDATE`) antes de transicionar.** Por que: serializa o
   cancelamento contra compras concorrentes — uma compra que entra na mesma janela ou enxerga o evento
   cancelado (e vira 404/409) ou termina antes e é transicionada pelo `UPDATE`. Coerente com a decisão
   de R07 (PRD §10).

6. **A blindagem contra resposta tardia mora no `pagamentos.webhook.aplicar_resultado` (F3), não aqui.**
   `aplicar_resultado` rejeita/ignora transição quando o evento do ingresso está `cancelled`. Aqui
   `cancelar_evento` apenas grava o estado `cancelled`; é ele que "desliga" a futura resposta do
   gateway. Aresta E13.

7. **Irreversibilidade:** o evento vai a `cancelled` e permanece; as rotas de edição e publicação (F1)
   recusam operação sobre evento `cancelled`. Por que: R11 — não pode ser editado nem republicado.

8. **Disponibilidade zero de graça:** `vagas_disponiveis` (F4) já devolve 0 quando o evento está
   `cancelled`; cancelar não precisa mexer em vagas. Por que: R05.

9. **Escopo por dono:** `organizador_id` é conferido contra `eventos.organizador_id`; diferente → recusa
   (sem vazar dados de A). Por que: R13/E14.

10. **Assinatura única de escrita:** qualquer canal (a página de gestão) chama só `cancelar_evento`;
    nenhum outro ponto faz os `UPDATE` em massa.

## Interfaces

### Provê (assinatura congelada da seção 9)

- `cancelamento.servico.cancelar_evento(conn, evento_id, organizador_id) -> Evento`
  - **Parâmetros:** `conn` (transação), `evento_id`, `organizador_id` (quem solicita).
  - **Retorno:** o `Evento` já com `status = 'cancelled'`.
  - **Erros previstos:** evento inexistente → não encontrado; evento não `published` (ex.: `draft`),
    evento já `cancelled`, ou `organizador_id` ≠ dono → recusa sem alterar nada.
  - **Efeito colateral:** transiciona em massa os ingressos do evento (decisão 3).

### Consome (assinaturas congeladas da seção 9)

- `eventos.servico.carregar_evento(conn, evento_id) -> Evento | None` — resolve o evento e o `status`.
- `contas.guardas.exigir_evento_do_organizador` — aplica o recorte de R13 na rota antes da chamada.
- `compra.inventario.vagas_disponiveis` — usado depois (pela página/painel) para exibir 0; F7 não
  recalcula vagas.
- `pagamentos.webhook.aplicar_resultado(conn, referencia, resultado)` — **F3**; é ele que consulta o
  estado do evento para blindar contra resposta tardia (E13). F7 não altera essa função.

## Modelo de dados

- `eventos`: escreve `status = 'cancelled'`; lê `organizador_id`, `status`.
- `ingressos`: escreve `status` (`confirmado→refunded`, `pending→cancelled`); lê `evento_id`, `status`.

Índices que importam:

- `ingressos(evento_id)` — os `UPDATE` em massa filtram por `evento_id` e `status`.
- `eventos(status)` — a vitrine e a listagem da API filtram por `status`; cancelar já as remove.

## Riscos e armadilhas

- **Cancelar o evento e "esquecer" os ingressos** (ou fazer em dois passos não atômicos): deixa
  confirmados que não viram estornados — fura X12 e o painel.
- **Transicionar os `declined`:** R11/X12 exigem que só `confirmed` e `pending` mudem.
- **Não blindar a resposta tardia:** um `…0004` que responde depois ressuscita `cancelled` para
  `declined` — fura X13/R11.
- **Permitir cancelar `draft`:** fura X11.
- **Permitir editar/republicar após cancelar:** fura F7-C3.
- **Serializar mal:** cancelar sem travar a linha do evento permite que uma compra simultânea crie um
  ingresso depois da transição (ele nasce `pending` e fica órfão) — fura X12.
- **Vazar dados de outro organizador** no erro de escopo — fura F7-C4/X14.

## Regras do brief cobertas

R05 (disponibilidade zero em evento cancelado), R11 (cancelamento irreversível, transição em massa e
blindagem contra resposta tardia).
