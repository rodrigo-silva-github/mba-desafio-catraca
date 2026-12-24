# Auditoria integral — validação dos sete achados e o que mudou

**Data:** 2026-12-24 · **Commit auditado:** `8471776` · **Ferramenta/modelo:** Hermes Agent
(revalidação de artefatos; os agentes que *implementaram* não participaram da conferência).

A auditoria integral de 2026-12-24 (registrada em `PENDENCIAS-DA-AUDITORIA.md`, seção "Auditoria
integral") levantou **sete pendências novas** sobre o entregável, depois de a terceira validação
independente ter fechado o X05. Cada uma foi **conferida contra o repositório antes de virar
correção** — duas se confirmaram só em parte, e o resto se confirmou inteiro. Este documento é o
registro do que se verificou e do que mudou.

## Os sete achados, um por um

| # | Achado | Veredito | Prova / correção |
|---|---|---|---|
| 1 | O grafo do PRD não reflete as dependências declaradas: falta `F4→F1` (F1 usa `vagas_ocupadas`) e `F1→F2` (a guarda de F2 lê `carregar_evento`), e o PRD dizia que F2 "não consome nada" | **Confirmado** | As duas dependências são **reais no código**: `app/catraca/features/eventos/servico.py:218` chama `inventario.vagas_ocupadas`, e `app/catraca/features/contas/guardas.py:60-62` importa e chama `eventos.carregar_evento`. Corrigido no `docs/prd.md` (arestas E19 e E20 na tabela, critérios X19 e X20 na seção 7.2, cobertura de R03/R05/R04/R13, as prosas "Consome" de F1 e F2, e a justificativa da onda 1) e nos contratos de F1, F2 e F4 |
| 2 | Três comandos de contrato não observam o que prometem: F4-X09 não segue o `303`, F5-C5 descarta os corpos, F7-C2 tem o cronômetro em comentário e chama `espera_status` que o contrato não define | **Confirmado** | `curl` sem `-L` num `303` não imprime corpo nenhum; `-o /dev/null` descarta o `{"error":"unauthorized"}` prometido; e `espera_status` não existia no contrato de F7 (só no texto comentado). Os três corrigidos, e **os três comandos novos executados** — saída abaixo |
| 3 | Dois relatórios de F2 afirmam que o segundo `curl` do F2-C5 não tem `-w`, mas o contrato tem | **Confirmado** | `git show 48dacb5:features/F2-contas/contrato.md` mostra o `-w` no comando, no commit que a rodada 3 avaliou. Relatório não se edita: registrado em `docs/evidencias/errata-relatorios-f2.md` |
| 4 | X13 do fluxo pode usar cobrança antiga: filtra pelo final do cartão e pega `cobrancas[-1]`, e o gateway devolve da mais recente para a mais antiga | **Confirmado** | `gateway/gateway/main.py:180-185` devolve `reversed(_cobrancas)`; num rerun, a última da lista é a **mais velha**, já entregue. Agora o fluxo resolve a `referencia_pagamento` do ingresso no banco e casa a cobrança **por referência exata** |
| 5 | O fluxo direto não é portátil: `date -d`, `%s%N` e `python3`, enquanto o README promete só Docker e Git | **Confirmado** | `date -d` e `%N` são extensões do GNU date, ausentes no macOS. O fluxo não usa mais nenhum dos dois (a conta de datas saiu para o `python3` que o script já exigia; o `%s%N` desapareceu porque o teto passou a ser medido pelo banco). O README passou a dizer o que o comando direto exige e a apontar o caminho em container |
| 6 | A referência do último commit do PR #2 no README está errada (`bd74d0b`, e é `429468a`) | **Confirmado** | `git log --oneline bd74d0b..429468a` devolve `429468a`: ele é **descendente** de `bd74d0b`, logo é o último. Corrigido no README |
| 7 | A medição do X05 pode subestimar: `criado_em` nasce com o `INSERT`, e autenticação/validação rodam antes | **Confirmado** | `app/catraca/features/compra/rotas.py:61-89`: a guarda de participante e a validação do cartão acontecem **antes** de a transação abrir. Não é reprovação observada — os tempos passaram —, e a definição ficou escrita nos contratos do F3 e do F4 |

## As saídas dos comandos novos (executados, não presumidos)

```
=== [1] X20 — evento de outro organizador x id inexistente ===
B logado no evento de A: 404   (esperado 404)
o corpo vaza o nome? 0   (esperado 0)
id inexistente:         404   (esperado 404)
A no proprio evento:    1   (esperado >=1)

=== [2] X19 — uma ocupada confirmada + uma pendente ===
status do rapido:  confirmed
status do lento:   pending
ocupadas:          2   (esperado 2)
lotacao 1:         400   (esperado 400)
lotacao 2:         303   (esperado 303)
lotacao no banco:  2   (esperado 2)

=== [3] F4-X09 — as mensagens do check-in ===
no evento dele:
  Location: /organizador/eventos/evt_vc3xsk?checkin=Entrada+liberada
Entrada liberada
em outro evento:
  Location: /organizador/eventos/evt_9pwwah?checkin=Ingresso+inv%C3%A1lido+para+este+evento
Ingresso inválido para este evento

=== [4] F5-C5 — os seis pares codigo + error ===
sem chave (events): 401 unauthorized
chave errada (events): 401 unauthorized
sem chave (tickets/tkt_5zq526): 401 unauthorized
chave errada (tickets/tkt_5zq526): 401 unauthorized
sem chave (POST purchases): 401 unauthorized
chave errada (POST purchases): 401 unauthorized

=== [5] F7 — os helpers que o contrato agora define ===
espera_status em alvo que NÃO vira (pendente/0004): pending (não virou confirmed em 8 s)
tempo gasto: 8 s
status_ticket: confirmed   (esperado confirmed)
```

E o fluxo, com a busca da cobrança por referência e a medição pelo banco:

```
referência da cobrança de T5: cob_skk79dps
[ok]    a resposta tardia do 0003 foi entregue ao produto: true
...
verificações: 92
falhas: 0
```

## O que fica depois

Duas arestas novas no PRD significam **dois critérios novos** (X19 e X20): o entregável passa de 81
para **85 itens de contrato** — a conta é por **posição de item nos contratos**, e é por isso que dois
critérios novos somam **quatro** posições: X19 em F1 e em F4, X20 em F1 e em F2 (o mesmo critério é
executado pelos dois lados da aresta, como já acontecia com X01 em F1 e F2). Como os contratos de F1,
F2, F3, F4, F5, F6, F7 e F8 foram tocados
(achados 1, 2, 5 e 7), os relatórios vigentes deixam de atestar o contrato **vigente** — a mesma
situação do P1 da auditoria externa —, e a rodada 4 de avaliação cobre as oito features. Os
relatórios das rodadas 1 a 3 continuam onde estão: relatório não se edita.
