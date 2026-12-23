# Spec — F8 Painel do evento

## Escopo desta spec

Esta spec decide como as seis contas de R12 são calculadas e expostas: a assinatura de
`calcular_painel`, a estrutura `Painel` (seis campos), a diferença entre **Confirmados** e
**Check-ins**, a receita pelo **preço vigente por compra** (não o preço atual do evento) e a
disponibilidade zero em evento cancelado. Não decide o que a feature faz (PRD): decide as definições
de contagem e onde elas vivem (uma consulta derivada, nunca colunas).

## Decisões técnicas

1. **O painel é 100% derivado — seis contas sobre os ingressos, zero colunas contadoras.** Por que: o
   PRD §3 declara as contagens como derivações; uma coluna cacheada divergiria do estado real.
   Alternativa descartada: manter contadores em `eventos`.

2. **`calcular_painel(conn, evento) -> Painel` faz as contagens em uma passada** (ou poucas `SELECT`
   agregadas) sobre `ingressos` do evento. Por que: coerência (um só snapshot) e simplicidade.

3. **Definições exatas (R12):**
   - **Confirmados** = count(`status='confirmed'`) — **inclui** os que já passaram pelo check-in
     (F8-C1).
   - **Pendentes** = count(`status='pending'`).
   - **Check-ins** = count(`status='confirmed'` **e** `check_in_em IS NOT NULL`) — só confirmados.
   - **Vagas disponíveis** = `compra.inventario.vagas_disponiveis(conn, evento)` (zero se cancelado,
     R05) — **não** recalcular aqui (F8-C4).
   - **Receita** = `SUM(preco_centavos)` dos `status='confirmed'`, usando o **preço gravado no ingresso**
     (R03) — nunca `eventos.preco_centavos`.
   - **Estornados** = count(`status='refunded'`) — **não** entra em Confirmados nem em Receita
     (F8-C3).

4. **`estornados` é um `count` independente**, não derivado de outra conta. Por que: R12 o lista como
   número próprio e o cenário de cancelamento (X17) o exige.

5. **Check-ins **não** é subconjunto implícito de Confirmados na soma** — são números distintos e um
   não é subtraído do outro. O painel **mostra os seis** lado a lado. Por que: R12 e X16 (Confirmados
   3 com Check-ins 0).

6. **Vagas disponíveis reaproveita `vagas_disponiveis`** em vez de `lotação − pendentes − confirmados`
   inline. Por que: garante o mesmo número de R05, inclusive o zero em cancelado. Alternativa
   descartada: recomputar (risco de divergir de F4).

7. **`Painel` é uma dataclass** com os seis campos numéricos (`confirmados`, `pendentes`, `check_ins`,
   `vagas_disponiveis`, `receita_centavos`, `estornados`); a view formata `receita_centavos` como reais
   (`R$ 350,00`). Por que: separa cálculo de apresentação; a receita é somada em centavos.

8. **O painel é renderizado na mesma página de gestão (R04), só para o organizador dono.** Por que:
   E15/E18; a página já passa por `exigir_evento_do_organizador`.

9. **Receita em centavos internamente, exibida em reais.** Por que: `preco_centavos` é inteiro; somar
   floats introduz erro. Alternativa descartada: somar reais.

## Interfaces

### Provê (assinatura congelada da seção 9)

- `painel.servico.calcular_painel(conn, evento) -> Painel`
  - **Parâmetros:** `conn` (conexão/transação) e `evento` (o `Evento` já carregado e escopado ao dono).
  - **Retorno:** um `Painel` com `confirmados`, `pendentes`, `check_ins`, `vagas_disponiveis`,
    `receita_centavos`, `estornados`.
  - **Erros:** nenhum previsto; evento sem ingressos devolve todos os números 0 (e Vagas =
    lotação).
  - **Efeito colateral:** nenhum (somente leitura).

### Consome (assinaturas congeladas da seção 9)

- `compra.inventario.vagas_disponiveis(conn, evento) -> int` — o número de Vagas disponíveis (R05,
  zero em cancelado).
- Leitura de `ingressos` por evento: `status`, `preco_centavos`, `check_in_em` (dados criados por F4,
  marcados por F6, transicionados por F7).
- `contas.guardas.exigir_evento_do_organizador` — escopo do painel (E18), aplicado na rota.

## Modelo de dados

- `ingressos`: lê `evento_id`, `status`, `preco_centavos`, `check_in_em`. Nada é escrito.
- `eventos`: lê `lotacao` (via `vagas_disponiveis`) e `status` (para o zero em cancelado).

Índices que importam:

- `ingressos(evento_id)` — todas as agregações filtram por `evento_id`; um índice ajuda a passada de
  contagem. Um índice composto `ingressos(evento_id, status)` é o apoio natural das seis contas.

## Riscos e armadilhas

- **Somar estorno como receita** (o bug da primeira tentativa): Receita só soma `confirmed`; `refunded`
  fica de fora.
- **Receita pelo preço atual do evento** em vez do preço gravado no ingresso: quebra F8-C2/X16 quando o
  preço muda entre compras (mesmo evento com R$ 100, R$ 100 e R$ 150).
- **Confirmados excluindo quem fez check-in:** quebra F8-C1 — Confirmados **inclui** os usados.
- **Check-ins contando pendentes/declined:** só confirmados com `check_in_em` entram.
- **Recalcular Vagas inline** e divergir de R05 (ou não zerar em cancelado): quebra F8-C4/X17.
- **Vazar o painel de A para B** (sem escopo): quebra F8/E18.
- **Somar reais como float:** centavos perdidos; somar em centavos inteiros.

## Regras do brief cobertas

R03 (o preço vigente por compra alimenta a receita), R05 (vagas disponíveis, zero em cancelado),
R12 (as seis definições do painel).
