# Auditoria externa — o que foi validado, o que se confirmou e o que mudou

Este documento registra a **validação** de `PENDENCIAS-DA-AUDITORIA.md`, o parecer produzido
por um agente auditor independente sobre a entrega. A regra que se seguiu foi a de sempre:
nada foi aceito por autoridade nem descartado por conveniência — **cada achado foi
verificado no código e, quando era defeito, reproduzido antes de ser corrigido**.

O parecer do auditor **não foi editado**: ele é o documento dele, e fica como está. O que
mudou está nos commits, nos contratos e aqui.

## Resumo

| Achado da auditoria | Veredito da validação | O que mudou |
|---|---|---|
| **P1** — os relatórios são anteriores às correções dos contratos | **confirmado** | avaliação rodada 3: oito relatórios novos contra os contratos vigentes |
| **P2/X05** — o limite de 5 s não era verificado | **confirmado** | contratos de F3 e F4 medem; gateway com margem para o callback; fluxo cronometra |
| **P2/F1-C7** — não comprovava publicar na página em rascunho | **confirmado** | o item abre um rascunho e exige o bloco `publicar` na mesma URL |
| **P2/X13** — não provava a entrega do callback | **confirmado** | contratos de F3 e F7 e o fluxo exigem `entregue: true` |
| **P2/F7-C2** — a medição dos 10 s era manual | **confirmado** (menor) | o item cronometra do POST do cancelamento até os dois status virarem |
| **R03** — edição concorrente podia reduzir a lotação abaixo do ocupado | **confirmado e reproduzido** | `editar_evento` toma a trava da linha do evento antes de ler |
| **R10/R11** — check-in concorrente podia usar ingresso estornado | **confirmado e reproduzido** | a gravação do check-in passa a exigir `status = confirmed` |

Nenhum achado caiu: **os sete se confirmaram**. Dois deles eram mais graves do que o próprio
auditor supunha — ele os apresentou como inferência ("não foram reproduzidos nesta
auditoria") e os dois se reproduziram, deterministicamente, em menos de 7 s.

## Os dois defeitos de produto (R03 e R11)

A auditoria foi explícita sobre o que exigia antes da correção: *"Antes de corrigir, criar
testes determinísticos de concorrência que falhem no estado atual."* Foi o que se fez:
`tests/test_concorrencia_edicao_e_cancelamento.py` força o intercalamento exato com duas
conexões de verdade e uma barreira no meio da operação — sem `sleep` e sem sorte.

### R03 — a edição contando antes de a compra commitar

O teste faz a compra de verdade, segura a transação dela **depois** da trava
(`SELECT ... FOR UPDATE`) e **antes** do INSERT, e só então dispara a edição para lotação 3.
No código anterior, a edição contava 3 vagas (a compra ainda não era visível) e gravava 3
depois que a compra commitou:

```
/testes/test_concorrencia_edicao_e_cancelamento.py:158: AssertionError: R03 violado sob
concorrência: 4 vagas ocupadas com lotação 3 — a edição contou antes da compra e gravou depois
```

Correção: `editar_evento` passa a tomar **a mesma trava** que `abrir_compra` e o cancelamento
já tomam (ADR 0002), **antes de qualquer leitura**. A edição e a compra serializam: quem
chega depois lê o estado de quem commitou — e a edição para 3 é **recusada**, porque são 4
vagas ocupadas.

### R11 — o check-in correndo com o cancelamento

O teste lê o ingresso como o produto lê (evento `published`, ingresso `confirmed`) e cancela
o evento inteiro — com a trava e o commit — antes de deixar a gravação acontecer:

```
/testes/test_concorrencia_edicao_e_cancelamento.py:236: AssertionError: R11 violado sob
concorrência: o check-in marcou como usado um ingresso que o cancelamento estornou
(status 'refunded', mensagem devolvida 'Entrada liberada')
```

O organizador via **"Entrada liberada"** para um ingresso que o cancelamento já havia
estornado, e o ingresso ficava com `check_in_em` preenchido. Correção: a gravação passa a
exigir `status = confirmed`; quando não grava, o produto reaplica a lista ordenada de R10
sobre o estado de agora para dizer **qual** é a situação (evento cancelado, ingresso não
confirmado, ou já utilizado) — em vez de adivinhar pelo estado lido antes.

### Depois da correção

Os dois testes passaram, e ficaram na suíte como regressão:

```
$ docker compose --profile testes run --rm --no-deps testes pytest -q \
    /testes/test_concorrencia_edicao_e_cancelamento.py
..                                                                       [100%]
2 passed in 6.58s
```

Nada mais mudou no produto. As duas invariantes (R03 e R11) passaram a estar **citadas nos
contratos** (F1-C5 e F6-C3), com o teste como evidência a arquivar — antes elas só existiam
no caminho sequencial, que é justamente onde a regra não se rompe.

## As quatro lacunas de verificação

Nenhuma delas era falha funcional: os comandos provavam a coisa certa, mas não o **limite**
que o critério declara.

- **X05 (F3 e F4).** O item pedia o ingresso `confirmed` e media a transição com teto folgado
  (15 s); o fluxo dormia 6 s e conferia o texto. Um produto que só confirmasse no sexto
  segundo passaria nos dois. Agora a medida é da **compra** até o ingresso virar, com
  relógio de nanossegundos, e o teto é 5 000 ms — no contrato e no fluxo (nas cinco
  confirmações: vitrine, T3, T4, C3 e T6).

  Isso obrigou uma correção no **gateway simulado**: o atraso do `0001` era sorteado entre 2
  e 5 s, e depois dele ainda vem a requisição do callback — um sorteio no topo da faixa
  estourava os 5 s por culpa do **dado**, não do produto. A faixa curta passou a ser
  sorteada até 4,5 s (`MARGEM_DO_CALLBACK` em `gateway/gateway/regras.py`), deixando 0,5 s
  para a volta do callback dentro do mesmo teto. Continua dentro do "entre 2 e 5 segundos"
  do brief, e a faixa lenta (`0003`/`0004`, 30–40 s) não mudou:

  ```
  $ docker compose exec -T gateway python -c "from gateway import regras; \
      a=[regras.decidir('0001')[1] for _ in range(20000)]; print(min(a), max(a))"
  2.0003019069772732 4.4997678658
  ```

- **F1-C7.** O item abria a página de gestão de um evento **publicado** e conferia edição,
  cancelamento e check-in; explicava que o bloco `publicar` só existe em rascunho e **não
  abria um rascunho**. Passa a criar um evento sem publicar e a exigir, na **mesma** URL
  própria, o bloco `publicar` — que é o que R04 pede.

- **X13 (F3 e F7).** O item conferia que o ingresso continuava `cancelled` e que o gateway
  gravou `approved`/`declined` — mas não que a resposta **chegou** ao produto. Um produto que
  nunca entregasse o callback passaria. Passa a exigir `entregue: true` (e o `entregue_em`),
  que é o que fecha o caminho todo: a resposta tardia chegou e o produto a ignorou. O passo 14
  do fluxo passou a conferir o mesmo.

- **F7-C2.** Os status eram conferidos logo após o cancelamento, mas o "em até 10 s" não era
  medido em canto nenhum do roteiro. Passa a cronometrar do POST do cancelamento até os dois
  status virarem (`<= 10 000 ms`).

## P1 — os relatórios e os contratos

O achado mais consequente, e o único que **não** se resolve com uma correção de código. A
regra do brief (itens 164 e 220–221) é que *o relatório mais recente de cada feature aprove
todos os itens do contrato vigente*. Os oito relatórios existentes atestavam
`354bbaf` (F1–F4) e `bc070c9` (F5–F8), commits anteriores às correções de contrato das PRs
#14 e #17 — e esta auditoria ainda acrescentou correções de contrato novas. Ou seja: havia
relatório para os contratos de ontem, não para os de hoje.

Correção: uma **terceira rodada de avaliação**, com oito avaliadores independentes de
contexto vazio, cada um executando o contrato vigente da sua feature, item por item, contra
o commit final, e escrevendo um relatório novo. Os relatórios anteriores **não foram
tocados** — continuam descrevendo o que avaliaram, que é o que os faz honestos.

Os oito relatórios estão em `features/F1..F8/relatorios/2026-12-23-avaliacao-rodada-3.md` e
cobrem **81 de 81 itens** dos contratos vigentes — a mesma contagem das rodadas anteriores —
com **zero reprovados**. Cada um declara o commit que avaliou: F1 em `f90735c`, F2 a F5 em
`48dacb5`, F6 a F8 em `618c546`. Os três são ancestrais do commit final, e os contratos de
F6, F7 e F8 não mudaram desde então; os de F1, F2, F3 e F5 mudaram, e é por isso que os
quatro foram reavaliados **depois** da correção (abaixo).

A rodada 3 também fez o que uma rodada de avaliação deve fazer: **achou defeitos de
contrato**. Ela não os consertou — quem conserta é quem implementa, e avaliador que conserta
deixa de ser avaliador. Os quatro que se confirmaram:

- **F1:** o contrato usava `$E1` e `$DRAFT` sem **nunca definir** nenhum dos dois — é o único
  contrato sem seção de estado de partida. Além disso o X06 **publica** o `$DRAFT` e o X11
  exige o **mesmo** evento em `draft`: os dois itens se contradiziam. E o X08 usava um `$EC`
  que ninguém definia, o que obrigou o avaliador a improvisar.
- **F2:** o estado de partida mandava tirar o id do evento do `redirect_url` do 303, que traz
  `?recado=…` no fim — o `$E1` ia contaminado e o comando seguinte falhava.
- **F3:** o item X05 chamava um ajudante (`status_do_ingresso`) que o contrato não define —
  **erro meu**, introduzido na correção do X05 desta própria auditoria. Trocado por
  `status_ticket`.
- **F5:** o `$E1` nascia com lotação 2, mas **três** itens compram nele (F5-C2, F5-C6 e X07) e
  o F5-C6(d) ainda cancela o evento — o contrato não fechava na ordem escrita.

Como essas correções mudam o contrato dessas quatro features, os relatórios de F1, F2, F3 e
F5 seriam **invalidados** por elas — e é por isso que os quatro foram avaliados outra vez
depois da correção, junto com o F4 (que precisou de rodada nova de qualquer forma: o primeiro
avaliador morreu no meio e não chegou a escrever o relatório). F6, F7 e F8 não tiveram
correção nenhuma e os relatórios deles valem como estão.

**E a correção do F1 errou na primeira tentativa.** Ao fechar o achado acima eu acrescentei ao
contrato do F1 um estado de partida que criava um `$E1` **já publicado** e com o **mesmo nome**
do evento do F1-C1. O `$E1`, porém, é o evento que o **próprio F1-C1 cria** (rascunho) e que o
**F1-C4 publica** — os itens dependem da ordem do documento. A reavaliação pegou os dois
efeitos e reprovou dois itens, corretamente:

- **F1-C1** — as contagens do próprio item (o `grep` da vitrine e o `jq` da API, que esperam
  `0`) devolviam `1`, por causa do evento clonado.
- **F1-C4** — `400` em vez de `303`, porque o `$E1` já estava publicado. O `400` é o
  comportamento **correto** do produto.

O avaliador ainda provou o produto por outro caminho (nome único → `draft`, vitrine `0`, API
`0`; rascunho fresco → `303` → `published`), o que mostra que o defeito era do contrato, não do
produto. A raiz foi corrigida e o F1 reavaliado uma terceira vez: **13 de 13, zero
reprovados**. Nesses dois itens o produto nunca esteve errado — o contrato é que o fazia
reprovar.

## Verificações executadas nesta validação

Todas no mesmo host, contra o commit final.

```
$ ./scripts/gates.sh
==> Gates: lint (ruff)
All checks passed!
==> Gates: testes automatizados (pytest)
151 passed in 205.25s (0:03:25)
==> Gates: passou
```

```
$ WEB=http://localhost:8000 ./scripts/fluxo-do-avaliador.sh
=== Resumo do fluxo (passos 1 a 16)
    verificações: 92
    falhas: 0

    Todos os passos passaram.
```

O parecer do auditor também registrou as verificações que ele mesmo rodou (`gates.sh` com
`149 passed`, o fluxo com 86 verificações e 0 falhas, `up.sh`/`down.sh`, `/saude` em 200, a
API sem chave em 401, o repositório público com os PRs mergeados). Todas conferem com o que
se obteve aqui; as contagens subiram porque a suíte ganhou os dois testes de concorrência
(149 → **151**) e o fluxo ganhou as medições e a prova de entrega (86 → **92**).

## Um ajuste de leitura

O parecer diz que o fluxo "prova a transição, não a latência". Estava certo e a frase era
minha: o próprio contrato antigo admitia isso por escrito. O que mudou não foi a conclusão do
auditor — foi a verificação, que passou a medir o que o critério cobra.

> **Nota de 2026-12-24.** A contagem de itens citada acima é a daquele momento (81). Depois dela,
> a auditoria integral acrescentou os critérios X19 e X20, o entregável passou a **85** posições de
> item, e a **quarta rodada** de avaliação fechou com 85 aprovados e 0 reprovados.
