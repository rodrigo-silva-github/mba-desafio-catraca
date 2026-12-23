# AGENTS.md — Catraca

Porta de entrada para qualquer agente (implementador, avaliador ou corretor) que for
mexer neste repositório. Leia isto antes de tocar em qualquer arquivo.

> Ferramentas que leem outro arquivo por convenção: este projeto não mantém um
> `CLAUDE.md` próprio. O `CLAUDE.md` da raiz é só um redirecionamento para **este**
> arquivo.

## O que é o produto

MVP de venda de ingressos para eventos pequenos. Organizador cria e publica eventos,
participante (ou parceiro pela API) compra ingresso, gateway **simulado** decide o
pagamento de forma assíncrona, organizador faz check-in, cancela e vê o painel.

O que manda é **`docs/prd.md`**: as features, o grafo de dependências, as ondas e os
critérios de aceite. O brief da fundadora (as regras `R01`–`R13`, o contrato fixo da API
de parceiros, a tabela do gateway e o fluxo do avaliador) está resumido no PRD e
referenciado em cada spec.

## Comandos

Há **três comandos**, e eles bastam. Nenhum exige arquivo `.env` nem passo manual.

| O que | Comando | O que faz |
|---|---|---|
| **subir** | `./scripts/up.sh` | sobe banco, gateway simulado e produto, **com a seed carregada**. Equivale a `docker compose up -d --build --wait`. Em clone limpo é o único passo. |
| **derrubar** | `./scripts/down.sh` | encerra tudo que a subida iniciou: nenhuma porta responde, nenhum container do projeto continua vivo. |
| **gates** | `./scripts/gates.sh` | sobe um ambiente isolado em modo rápido, roda **lint + testes automatizados** (incluindo a rajada de concorrência de R07) e derruba o ambiente no fim, inclusive quando falha. |

Extras: `./scripts/seed.sh` recarrega a seed (idempotente),
`./scripts/fluxo-do-avaliador.sh` roda os passos 1 a 16 do fluxo do avaliador conferindo
cada resultado esperado (92 verificações) e `docker compose --profile testes run --rm testes
pytest -q /testes` roda a suíte contra o ambiente que já está no ar.

## Endereços

| | Endereço |
|---|---|
| produto (`$WEB`) | `http://localhost:8000` |
| API de parceiros (`$API`) | `http://localhost:8000` (rotas sob `/api/partner`) |
| gateway simulado | `http://localhost:8099` |
| credenciais | seção **Credenciais** do `README.md` |

## Mapa dos artefatos

| Artefato | Onde |
|---|---|
| PRD (features, grafo, ondas, critérios) | `docs/prd.md` |
| spec, plano e contrato de cada feature | `features/<ID>-<slug>/{spec,plano,contrato}.md` |
| relatórios de avaliação (imutáveis) | `features/<ID>-<slug>/relatorios/` |
| arquivo de estado do projeto | `docs/estado.json` |
| decisões (ADRs) | `docs/adr/` |
| evidências cruas | `docs/evidencias/` |
| harness (subir/derrubar/gates/seed) | `scripts/`, `compose.yaml`, `tests/` |

## Regras do projeto (não são sugestões)

1. **Uma feature, um dono de arquivo.** Cada pacote em `app/catraca/features/<x>/` é de
   uma feature. Não edite o pacote de outra feature: use a interface dela.
2. **`app/catraca/dominio/`, `db.py`, `web.py`, `composicao.py` e `main.py` são
   congelados no alicerce.** Mudar qualquer coisa ali é uma PR de alicerce, com
   reavaliação das features afetadas — não é um ajuste de passagem.
3. **Os templates são divididos como o código.** `gestao.html` é de F1 e **inclui**
   `_painel.html` (F8), `_checkin.html` (F6) e `_cancelamento.html` (F7). Cada dono edita
   só o seu pedaço.
4. **Vocabulário de estado é o do brief.** `events.status` é `draft`, `published` ou
   `cancelled`; `tickets.status` é `pending`, `confirmed`, `declined`, `cancelled` ou
   `refunded`. O rótulo em português é só de tela, e vive em `dominio/estados.py`. Nunca
   escreva a string solta.
5. **Vaga ocupada é contagem, nunca coluna** (ADR 0002). Se você sentir vontade de
   guardar "quantos já venderam" numa coluna do evento, releia o ADR.
6. **Nada de chamada a gateway dentro da transação da compra nem dentro da resposta
   HTTP** (ADR 0003). A compra responde primeiro; o pagamento chega por callback.
7. **Nenhuma senha em claro dentro do produto**: no banco só existe hash (pbkdf2), e
   senha não vai para log nem para mensagem de erro. A exceção é a seção **Credenciais**
   do `README.md`, que o entregável exige: as contas da seed são de um ambiente local
   simulado, e o avaliador precisa delas para entrar.
8. **Teste automatizado junto com a feature.** Teste contra o ambiente de verdade, pela
   rede do compose — não mock. As fixtures estão em `tests/conftest.py` e os atalhos em
   `tests/apoio.py`.
9. **Quem implementa não avalia** (ADR 0004). Relatório de avaliação é escrito por um
   agente de contexto vazio e **nunca editado depois do commit que o criou**.
10. **Português do Brasil** em documentos, mensagens de commit, descrições de PR e textos
    de tela. Nada de espanhol.

## Como escrever um relatório de avaliação

0. **Antes de tudo, um artefato do visor para não perseguir fantasma.** Os comandos dos contratos
   usam a variável `$KEY` para o cabeçalho `X-Api-Key`. Algumas ferramentas de leitura desta máquina
   mascaram o valor desse cabeçalho e o exibem como `***`, deixando a aspa da linha parecer quebrada.
   O arquivo está correto: use `$KEY`, não substitua o texto, e não registre isso como defeito de
   contrato — já foi reportado duas vezes e é ruído do visor, não do repositório.
1. Rode o contrato da feature **como um estranho**: os comandos, na ordem, sem pular.
2. Registre, no cabeçalho: **data**, **commit avaliado** (`git rev-parse HEAD`),
   **ferramenta** e **modelo**.
3. Para cada item do contrato: **veredito** (aprovado / reprovado) e **evidência** (a
   saída do comando, o status HTTP, o trecho de banco).
4. Item reprovado: descreva o que se esperava, o que aconteceu e o comando que mostra.
   O relatório é commitado assim mesmo — a correção vem em outra PR e gera outro
   relatório.
5. Não edite um relatório já commitado, nem para corrigir uma vírgula.

## Ambiente de trabalho em ondas paralelas

Uma onda com mais de uma feature roda em `git worktree` — um diretório por feature, cada
um na sua branch, com portas de compose próprias:

```
git worktree add .worktrees/F1 -b feat/F1-eventos main
cd .worktrees/F1
WEB_PORT=8111 GATEWAY_PORTA=8211 DB_PORT=5511 COMPOSE_PROJECT_NAME=catraca-f1 \
  docker compose up -d --build --wait
```

O código é montado do checkout (`.:/srv/app:ro`), então cada worktree sobe o **seu**
código com o mesmo build. Ao terminar, o ambiente do worktree é derrubado com
`COMPOSE_PROJECT_NAME=catraca-f1 docker compose down -v`.
