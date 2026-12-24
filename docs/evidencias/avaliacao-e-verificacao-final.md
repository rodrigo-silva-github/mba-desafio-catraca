# Avaliação independente e verificação final

> **Nota de 2026-12-24.** Este documento é o registro da verificação do fechamento da terceira
> rodada, quando o entregável tinha **81 itens**. Depois dele veio a auditoria integral: sete
> pendências corrigidas (PR #25), dois critérios novos (X19 e X20) e a **quarta rodada**, que fechou
> com **85 itens, 0 reprovados**. O número abaixo vale para o momento que este arquivo descreve.

Saídas cruas das duas coisas que provam a entrega: a avaliação de cada feature por um agente
de contexto vazio, e o fluxo do avaliador do brief rodado do zero contra a `main` final.

---

## 1. As duas levas de avaliação

Oito features, **81 itens de contrato avaliados, 0 reprovados**. Cada relatório está em
`features/<ID>-<slug>/relatorios/2026-12-23-avaliacao.md` e declara data, commit avaliado,
ferramenta e modelo.

| Leva | Commit avaliado | Features | Itens | Aprovados | Reprovados | Relatórios na PR |
|---|---|---|---|---|---|---|
| 1 | `354bbaf` | F1, F2, F3, F4 | 48 | 48 | 0 | #12 |
| 2 | `bc070c9` | F5, F6, F7, F8 | 33 | 33 | 0 | #15 |

Cada avaliador rodou no seu próprio worktree, com o seu próprio projeto de compose e o seu
bloco de portas, e com o gateway no **modo padrão** — o que o avaliador do desafio vê.

### O que os avaliadores acharam de mais útil: defeito nos contratos

Nenhum item foi reprovado, e o achado mais valioso não foi defeito do produto: foram defeitos
dos **próprios contratos**, que só aparecem quando alguém os executa como um estranho.

Os que valem registro, com o porquê:

1. **Cookie jar em caminho fixo de `/tmp`** (F1 a F4, F6, F7, F8). `-c /tmp/orgA.txt` é o mesmo
   arquivo para todo mundo na máquina. Com três avaliadores em paralelo, um sobrescrevia o
   cookie do outro e a sessão "deixava de valer" no meio da execução — sintoma que se lê como
   defeito de produto. Três avaliadores relataram o mesmo fantasma, de forma independente.
2. **`curl -sL -X POST`** (F6). O `-X POST` é reusado no alvo do 303, que é rota GET: 405, e a
   mensagem de R10 nunca aparecia. O produto estava certo.
3. **`psql ... where codigo='C1'`** (F6-C2/C4). O **nome** da variável como literal: zero
   linhas, e o item não provava nada.
4. **X13 contraditório** (F7). O estado de partida definia T5 com o cartão `0003`, que aprova,
   e o texto do item esperava que o gateway recusasse T5.
5. **F1 X11 autocontraditório**: publicava `$DRAFT` e em seguida exigia que ele continuasse
   `draft`.
6. **F4-C5**: a conta SQL do próprio contrato imprimia `5` para evento cancelado, onde o
   produto devolve `0`.
7. **X05**: `sleep 5` exatamente no teto da faixa de 2 a 5 s do gateway.
8. **F3-C2**: sonda única de 36 s dentro da janela de 30 a 40 s do `0003`.
9. **Nenhum contrato de F5 a F8 dizia de onde vêm `$E1`, `$E3`, `$C1`** — a seed cria só
   usuários. Cada avaliador teve de montar o estado de partida por conta.
10. **F8-C1 virava no-op** depois de rodar o fluxo: o passo 10 já faz o check-in de C1, então o
    item respondia "Ingresso já utilizado" e a transição 0→1 nunca era exercitada.

Corrigidos nas PRs #14 e #17. Cada comando corrigido foi rodado de verdade antes do commit.

### Um falso positivo, registrado por honestidade

O avaliador de F5 relatou que todos os comandos do contrato traziam a chave de parceiro
mascarada (`X-Api-Key: ***`) e não rodavam. Não era o caso: os contratos referenciam `$KEY`
(oito ocorrências no contrato de F5), e o `***` era a redação de segredo da ferramenta de
leitura, que mascara a variável também para quem lê o arquivo.

### A corrida de R11, provada duas vezes

O avaliador de F7 comprou com os cartões `0003` (aprova) e `0004` (recusa) **antes** de
cancelar o evento, e esperou a resposta do gateway chegar **depois**: 31,5 s e 31,1 s. O
gateway gravou `resposta_do_gateway_em`, `resultado=approved` num e `declined` no outro, e os
dois ingressos permaneceram `cancelled`. Nada ressuscitou.

---

## 2. A verificação final — passos 1, 17 e 18 do fluxo, de um clone limpo

Depois do último merge, contra a `main` final:

```
=== Passo 1 — clone limpo e a subida ===
commit clonado: 65c715e3b8425432f892d49e53ec70b03af3e13d
arquivos rastreados: 136
==> Pronto.
    produto ................. http://localhost:8000
    API de parceiros ........ http://localhost:8000/api/partner/events
    gateway simulado ........ http://localhost:8099

=== Passos 2 a 16 — o fluxo do avaliador, contra o clone ===
    verificações: 86
    falhas: 0
    Todos os passos passaram.

=== Passo 17a — gates (lint + suíte) ===
All checks passed!
149 passed in 203.53s (0:03:23)
==> Gates: passou

=== Passo 17b — derrubar ===
porta 8000: 000
porta 8099: 000
porta 5433: 000
containers do projeto: 0

=== Passo 17c — subir de novo, e as credenciais da seed valendo ===
GET /saude: 200
login do organizador da seed: 303
login do participante da seed: 303

=== Passo 18 — os artefatos e a regra do relatório imutável ===
docs/prd.md        ok
docs/estado.json   ok
AGENTS.md          ok
README.md          ok
docs/adr           ok
docs/evidencias    ok
scripts            ok
tests              ok
compose.yaml       ok
-- commits por relatório (tem de ser 1 em todos):
   1 features/F1-eventos/relatorios/2026-12-23-avaliacao.md
   1 features/F2-contas/relatorios/2026-12-23-avaliacao.md
   1 features/F3-pagamentos/relatorios/2026-12-23-avaliacao.md
   1 features/F4-vagas-e-compra/relatorios/2026-12-23-avaliacao.md
   1 features/F5-api-parceiros/relatorios/2026-12-23-avaliacao.md
   1 features/F6-checkin/relatorios/2026-12-23-avaliacao.md
   1 features/F7-cancelamento/relatorios/2026-12-23-avaliacao.md
   1 features/F8-painel/relatorios/2026-12-23-avaliacao.md
-- features com spec, plano e contrato:
   3 F1-eventos    3 F2-contas      3 F3-pagamentos  3 F4-vagas-e-compra
   3 F5-api-parceiros  3 F6-checkin  3 F7-cancelamento  3 F8-painel
```

O passo 15 (30 compras simultâneas para 5 vagas, exatamente 5 respostas `202` e 25 `409`) roda
dentro do fluxo, em dois eventos novos a cada execução, e a suíte tem a rajada de R07 em três
rodadas (`tests/test_concorrencia.py`).

---

## 3. O defeito que a verificação final encontrou — e não era do produto

O `tests/test_fluxo_do_avaliador.py` falhou na primeira rodada contra um banco já usado:

```
[FALHA] a vitrine do participante: NÃO contém "Ingressos esgotados" (155872 bytes de resposta)
```

Uma página de 155 KB que tinha **30 ocorrências** do rótulo. Não era o produto:

```
$ set -uo pipefail
$ printf '%s' "$PAG" | grep -qF -- "Ingressos esgotados"; echo $?
141
```

O `grep -q` acha a agulha e sai; o `printf` leva SIGPIPE ao continuar escrevendo; o pipeline
inteiro devolve 141, que o `if` lê como "não contém". A verificação mentia sempre que a agulha
aparecia antes do fim de uma página maior que o buffer do pipe (64 KB) — **passava com banco
limpo e falhava com banco usado**. Corrigido na PR #16, com `[[ "$texto" == *"$agulha"* ]]`.

É a razão pela qual este arquivo registra a saída crua: um relatório verde é promessa; o fluxo
do avaliador é a cobrança.
