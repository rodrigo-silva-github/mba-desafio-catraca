# ADR 0004 — Avaliação independente: contexto vazio, relatório imutável

## Contexto

O brief nomeia o problema pelo sintoma: *"Cada agente jurava que a sua parte estava
pronta, e estava, sozinha."* Quem implementa uma feature tem dois incentivos
enviesados — conhece as decisões que tomou (então testa o que já sabe que funciona) e
quer que o próprio trabalho pareça pronto. A avaliação tem de vir de fora, com o
contrato como única fonte do que era esperado, e tem de virar um artefato que não se
pode ajustar depois.

## Opções consideradas

1. **O implementador avalia o próprio trabalho.** É o viés puro (self-evaluation bias).
   Descartado pelo brief, não por preferência.
2. **A mesma sessão do implementador, pedindo "agora avalie".** O contexto já está
   contaminado: o avaliador sabe *por que* cada linha existe, e essa é exatamente a
   informação que enviesa.
3. **Outra sessão, de contexto vazio, com o contrato e os comandos.** O avaliador parte
   do zero, executa o contrato como um estranho executaria.
4. **Um agente diferente do mesmo provedor, avaliando no mesmo commit.** O que muda é o
   contexto, não o modelo — e é o contexto que carrega o viés aqui.

## Decisão

**Quem implementa não avalia.** Cada feature é implementada por um agente em
`delegate_task` com contexto isolado (a spec, o plano, o contrato e o código congelado
do alicerce — nunca a conversa de quem orquestra) e **avaliada por um segundo agente,
num subagente novo de contexto vazio**, que recebe apenas: o brief, o PRD, o contrato
da feature, o endereço do ambiente e o mapa do repositório.

Regras do relatório, que é o artefato desta decisão:

- vive em `features/<ID>/relatorios/<NNNN>-<data>-<avaliador>.md` e **nunca é editado
  depois do commit que o criou** — a entrega é conferida com
  `git log --format="%h %ad" -- caminho/do/relatorio.md`, que tem de mostrar **um único
  commit**;
- registra **data, commit avaliado, ferramenta, modelo** e o **veredito de cada item do
  contrato, com evidência** (saída de comando, resposta HTTP, trecho de banco);
- item reprovado volta para correção **em uma PR nova** e gera **um relatório novo** (o
  reprovado permanece onde está: relatório não se reescreve, e a história do que falhou
  é parte da prova);
- a avaliação atesta a feature **no commit avaliado, na branch ou na main**; quando uma
  feature posterior muda o comportamento de outra, quem pega a regressão é o
  `test_fluxo_do_avaliador.py`, rodado na main ao final.

O agente de código desta entrega é o **Hermes Agent**; o modelo de cada execução está
declarado no cabeçalho de cada relatório.

## Consequências

- O avaliador repete o contrato como um estranho — inclusive descobrindo que um item é
  verificável só na main, quando a feature vizinha ainda não existe. Isso é registrado
  no relatório, não escondido.
- Relatórios reprovados **ficam** no repositório. A contagem de relatórios de uma
  feature não é um detalhe: é o histórico de quantas vezes ela precisou voltar.
- Custa mais: cada feature é executada ao menos duas vezes (implementação e avaliação),
  e cada correção custa um ciclo inteiro. É o preço de não aceitar "está pronto" como
  resposta.
- **Limitação declarada:** o avaliador e o implementador são o mesmo *modelo*, ainda que
  em contextos separados. Nesta entrega não houve modelos distintos escalados por
  feature; o que isola é o contexto e o roteiro do contrato, e o relatório diz isso.
