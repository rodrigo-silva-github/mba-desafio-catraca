# ADR 0005 — Modos do harness: padrão do avaliador e modo rápido dos gates

## Contexto

Duas exigências do brief se cruzam. A primeira: o **modo padrão** usa o gateway
simulado com os atrasos da tabela (`0001`/`0002` entre 2 s e 5 s; `0003`/`0004` entre
30 s e 40 s), e é o modo que o avaliador roda. A segunda: o **comando de gates** roda a
suíte automatizada e passa. Se a suíte usasse os atrasos reais, um único teste de
recusa lenta custaria 40 segundos, e o fluxo inteiro passaria de vários minutos — caro
demais para rodar a cada PR, e propenso a estourar prazo.

O próprio brief admite a saída: *"Nada impede que o atraso seja configurável no seu
ambiente de testes, desde que o modo padrão, o do avaliador, siga a lista do gateway."*

## Opções consideradas

1. **Só o modo normal.** Honesto e insuportável de rodar em CI. O gate ficaria lento o
   bastante para ser pulado — o pior resultado possível.
2. **Só o modo rápido.** Nada provaria o modo que o avaliador usa.
3. **Atrasar o teste com `sleep` no lugar de esperar o gateway.** Testa o teste, não o
   produto, e esconde justamente a assincronia.
4. **Modo rápido só nos gates, com ambiente isolado, e um fluxo completo em modo normal
   rodado à parte.** Cada gate roda rápido; a entrega exige, ao final, uma passagem do
   fluxo inteiro no modo padrão.

## Decisão

- **`GATEWAY_SPEED=normal` é o padrão do produto** (`compose.yaml`, `.env.example`): é o
  que `./scripts/up.sh` sobe e é o modo que o avaliador usa, com os atrasos do brief.
- **`./scripts/gates.sh` sobe um ambiente próprio e isolado** — nome de projeto
  (`catraca-gates`), portas (8137/8138/5434) e volumes distintos — com
  **`GATEWAY_SPEED=rapido`**, que **divide o atraso por 10 e não muda nenhum veredicto**.
  Ao final, os gates **derrubam o próprio ambiente**, inclusive quando falham: a entrega
  exige que, depois de derrubar, nenhum container do projeto continue vivo.
- O modo rápido é o **único** lugar onde o atraso muda, e ele não é uma variável do
  produto: é do gateway simulado (`gateway/gateway/regras.py`). O produto não sabe que
  existe.
- O **fluxo do avaliador em modo normal** é `tests/test_fluxo_do_avaliador.py`, e é
  rodado na main ao final — é ele que fecha a conta no modo que conta.

## Consequências

- Rodar `./scripts/gates.sh` com o ambiente normal no ar não atrapalha: são projetos,
  portas e volumes diferentes. O avaliador pode ter o produto aberto em `:8000` e rodar
  os gates.
- Nenhum gate depende de espera longa; a suíte roda em segundos, e o que demora fica
  marcado com `@pytest.mark.lento` — rodado de propósito, não por acidente.
- **Limitação declarada:** o modo rápido poderia, em tese, esconder uma regressão que só
  apareça com o atraso real (uma corrida entre o cancelamento e o callback, por
  exemplo). É exatamente o que `test_fluxo_do_avaliador.py` cobre no modo normal, e é a
  razão de ele existir separado.
