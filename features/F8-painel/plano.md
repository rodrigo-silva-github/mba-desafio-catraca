# Plano — F8 Painel do evento

## Pré-requisitos

- **Onda 1 na `main`:** F1 (painel renderizado na página de gestão, R04) e F2 (escopo do organizador
  dono, R13).
- **Onda 2 na `main`:** F4 (ingressos com `status`, `price_cents`, `checked_in_at` e
  `vagas_disponiveis`) e **F6** (check-ins gravados em `checked_in_at`).
- **Onda 4, em paralelo:** **F7** (evento cancelado → `refunded`/`cancelled` e disponibilidade zero).
- **Ambiente:** `./scripts/up.sh`; organizador A e B; um evento com ingressos `confirmed` de valores
  diferentes (após mudar o preço) e um cancelado.
- **Modelo:** `tickets.price_cents` é o preço vigente no momento da compra (R03).

## Etapas

1. **Implementar `calcular_painel` como consulta derivada.**
   - O que fazer: contar Confirmados (`confirmed`), Pendentes (`pending`), Check-ins
     (`confirmed` com `checked_in_at`), Estornados (`refunded`); somar Receita em centavos dos
     `confirmed`; obter Vagas via `vagas_disponiveis`; devolver uma dataclass `Painel`.
   - Arquivos tocados: `app/painel/servico.py`.
   - Comando que comprova:
     ```
     pytest tests/test_painel.py -q -k contagens
     ```

2. **Renderizar os seis números na página de gestão.**
   - O que fazer: passar o `Painel` para o template; formatar `receita_cents` como `R$ 350,00`; manter
     o painel na mesma página da edição/check-in (R04).
   - Arquivos tocados: `app/painel/rotas.py`, `app/templates/gestao.html`.
   - Comando que comprova:
     ```
     curl -s -b cookA "$WEB/eventos/$E1" | grep -Eo '(Confirmados|Pendentes|Check-ins|Vagas disponíveis|Receita|Estornados)[^<]*</[^>]+>[^<]*<[^>]+>[^<]*'
     ```

3. **Garantir o preço vigente por compra na receita.**
   - O que fazer: somar `tickets.price_cents` (gravado no ingresso), nunca `events.price_cents`.
   - Arquivos tocados: `app/painel/servico.py`.
   - Comando que comprova (três compras: R$100, R$100, R$150 → R$350,00):
     ```
     pytest tests/test_painel.py -q -k receita_preco_vigente
     ```

4. **Zerar Vagas e revelar Estornados em evento cancelado (integração com F7).**
   - O que fazer: confirmar que `vagas_disponiveis` devolve 0 e que `estornados` conta os `refunded`
     após o cancelamento; o painel do evento cancelado mostra Confirmados 0 / Receita R$ 0,00 /
     Estornados = confirmados de antes.
   - Arquivos tocados: `app/painel/servico.py` (validação cruzada).
   - Comando que comprova:
     ```
     docker compose exec db psql -c "select status,count(*) from tickets where event_id='<E3>' group by status;"
     curl -s -b cookA "$WEB/eventos/$E3" | grep -o 'Estornados'
     ```

5. **Aplicar o escopo de dono e escrever os testes.**
   - O que fazer: proteger a rota com `exigir_evento_do_organizador`; `tests/test_painel.py` cobrindo
     `F8-C1..C5` e o escopo; rodar o gate.
   - Arquivos tocados: `app/painel/rotas.py`, `tests/test_painel.py`.
   - Comando que comprova:
     ```
     pytest tests/test_painel.py -q && ./scripts/gates.sh
     curl -s -b cookB "$WEB/eventos/$E1" | grep -c 'Confirmados'   # 0 (não vê o painel de A)
     ```

## Definition of Done desta feature

- [ ] Os seis números aparecem na página de gestão (R04), para o organizador dono.
- [ ] Confirmados inclui quem fez check-in; Check-ins = confirmados com `checked_in_at` (F8-C1).
- [ ] Receita usa o preço gravado em cada compra e não o preço atual do evento (F8-C2/X16).
- [ ] Estornados conta `refunded` e não entra em Confirmados nem em Receita (F8-C3).
- [ ] Vagas disponíveis = R05, zero em cancelado (F8-C4/X17).
- [ ] Os seis números batem com o estado dos ingressos no fim do Fluxo do avaliador (F8-C5).
- [ ] X15, X16, X17 e X18 verificados; B não vê nenhum número do painel de A.
- [ ] `pytest tests/test_painel.py` e `./scripts/gates.sh` passam na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra X16/F8-C2:** somar o preço atual do evento (ou usar float) dá receita errada quando o preço
  muda entre compras no mesmo evento.
- **Quebra F8-C1:** excluir os check-ins de Confirmados, inalinhado com F6-C2 (que diz "painel
  Check-ins 1" mantendo o confirmado).
- **Quebra X17/F8-C4:** não zerar Vagas em cancelado ou não contar os `refunded` como Estornados — o
  painel do evento cancelado fica errado.
- **Soma de Estornos como Receita** (o bug original) se a receita incluir `refunded`.
- **Fura R13 (X18):** sem o escopo de dono, B vê os números de A pela URL direta.
- **Diverge de R05:** recalcular Vagas inline em vez de chamar `vagas_disponiveis`.
