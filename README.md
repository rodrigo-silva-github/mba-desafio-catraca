# Catraca

MVP de venda de ingressos para eventos pequenos (shows em bar, workshops, meetups),
construído **do zero, em modo agente**, a partir do brief da fundadora — com PRD, spec,
plano e contrato por feature, entrega em ondas (três delas em paralelo) e avaliação
independente de quem implementou.

O brief nasceu de um fracasso: a primeira tentativa do produto foi feita feature a
feature, cada uma passou sozinha e o conjunto quebrou — evento cancelado continuava
deixando gente entrar, o painel somava estorno como receita e um show de 100 lugares
vendeu 112 ingressos. Este repositório é a segunda tentativa, com as regras valendo
**quando as features se encontram**.

---

## Como rodar

Pré-requisitos: **Docker** (com `docker compose`) e **Git**. Nada mais — nem Node, nem
Python, nem arquivo `.env`. O runtime do produto vive na imagem.

Uma exceção, dita para não surpreender: o `fluxo-do-avaliador.sh` é um roteiro de **host** e
usa `python3` (só biblioteca padrão — ler o JSON do gateway, as datas do formulário e, quando
existe, o banco pelo psycopg). Não usa `date -d` nem `%N` do GNU date, que o macOS não tem.
Sem `python3` na máquina, o mesmo roteiro roda inteiro dentro do container, pelo alvo de
testes (a linha do `pytest` em "Extras úteis" abaixo); `up.sh`, `down.sh` e `gates.sh` não
dependem disso.

```bash
git clone https://github.com/rodrigo-silva-github/mba-desafio-catraca.git
cd mba-desafio-catraca
./scripts/up.sh          # sobe tudo e carrega a seed
```

`./scripts/up.sh` equivale a `docker compose up -d --build --wait` seguido da conferência
da seed. Em um clone limpo é o **único** passo: o produto fica acessível com a seed
carregada.

| Comando | O que faz |
|---|---|
| `./scripts/up.sh` | **sobe** banco, gateway simulado e produto, com a seed carregada |
| `./scripts/down.sh` | **derruba** tudo que a subida iniciou — nenhuma porta responde, nenhum container do projeto fica vivo |
| `./scripts/gates.sh` | roda **lint + testes automatizados** (inclui a rajada de concorrência de R07) em um ambiente isolado, e derruba o ambiente no fim |

Extras úteis:

```bash
./scripts/seed.sh                                   # recarrega a seed (idempotente)
./scripts/fluxo-do-avaliador.sh                     # o fluxo do brief (passos 1 a 16), verificado
docker compose --profile testes run --rm testes pytest -q /testes   # suíte contra o ambiente no ar
docker compose --profile testes run --rm testes \
  pytest -q /testes/test_fluxo_do_avaliador.py      # o fluxo do brief, de ponta a ponta
```

O `fluxo-do-avaliador.sh` executa os passos 1 a 16 do brief e **confere** cada resultado
esperado: são 92 verificações, e ele sai com erro dizendo o que se esperava e o que veio,
em vez de imprimir o que aconteceu para alguém conferir a olho. Duas delas não se contentam
com o texto na tela: a confirmação do ingresso é **cronometrada** (o teto de 5 s de X05/R08
é medido, não presumido) e o `entregue` do gateway é conferido para provar que a resposta
tardia chegou ao produto. Contra um banco já usado,
passe um sufixo (`SUFIXO=abc`) para os nomes dos eventos não colidirem.

O modo padrão usa o **gateway de pagamento simulado** deste repositório e **não exige
nenhuma chave real**.

## Endereços

| | Endereço |
|---|---|
| produto (`$WEB`) | `http://localhost:8000` |
| API de parceiros (`$API`) | `http://localhost:8000` — as três rotas vivem sob `/api/partner`, então a listagem é `$API/api/partner/events` |
| gateway simulado | `http://localhost:8099` (as cobranças recebidas ficam em `GET /cobrancas`) |

As portas são parametrizáveis (`WEB_PORT`, `GATEWAY_PORTA`, `DB_PORT`) — ver
`.env.example`.

## Credenciais

Vêm da **seed**, que roda na subida. A chave de parceiro vem do ambiente.

| Papel | E-mail | Senha |
|---|---|---|
| organizador A | `ana.organizadora@catraca.dev` | `organizador123` |
| organizador B | `bruno.organizador@catraca.dev` | `organizador123` |
| participante | `paula.participante@catraca.dev` | `participante123` |

| | |
|---|---|
| chave de parceiro (`X-Api-Key`) | `catraca-parceiro-local` |

Organizadores **não** se cadastram pelo produto: as contas vêm da seed (é fora de
escopo por decisão do brief). O participante pode criar a própria conta pela tela de
cadastro.

Exemplo do fluxo do avaliador, do primeiro comando:

```bash
export WEB=http://localhost:8000
export API=http://localhost:8000
export KEY=catraca-parceiro-local

curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events"
```

---

## Mapa dos artefatos

| Artefato | Onde |
|---|---|
| **PRD** — features, provê/consome, grafo de dependências, ondas, critérios de aceite (inclusive os cross-feature), fora de escopo | [`docs/prd.md`](docs/prd.md) |
| **spec, plano e contrato** de cada feature | `features/<ID>-<slug>/{spec,plano,contrato}.md` |
| **relatórios de avaliação** (imutáveis, um por rodada) | `features/<ID>-<slug>/relatorios/` |
| **arquivo de estado do projeto** | [`docs/estado.json`](docs/estado.json) |
| **AGENTS.md** (porta de entrada dos agentes) | [`AGENTS.md`](AGENTS.md) |
| **decisões** (ADRs) | [`docs/adr/`](docs/adr/) |
| **evidências cruas** (saídas de comando arquivadas) | [`docs/evidencias/`](docs/evidencias/) |
| **harness** (subir, derrubar, gates, seed) | [`scripts/`](scripts/), [`compose.yaml`](compose.yaml), [`tests/`](tests/) |
| **produto** | [`app/`](app/) |
| **gateway simulado** | [`gateway/`](gateway/) |

As oito features:

| ID | Feature | Onda | Pasta |
|---|---|---|---|
| F1 | Eventos: criação, edição e publicação | 1 (paralela) | [`features/F1-eventos`](features/F1-eventos) |
| F2 | Contas, sessão e escopo de acesso | 1 (paralela) | [`features/F2-contas`](features/F2-contas) |
| F3 | Pagamentos: gateway simulado e resposta assíncrona | 1 (paralela) | [`features/F3-pagamentos`](features/F3-pagamentos) |
| F4 | Vagas, compra na vitrine e Meus ingressos | 2 | [`features/F4-vagas-e-compra`](features/F4-vagas-e-compra) |
| F5 | API de parceiros | 3 (paralela) | [`features/F5-api-parceiros`](features/F5-api-parceiros) |
| F6 | Check-in | 3 (paralela) | [`features/F6-checkin`](features/F6-checkin) |
| F7 | Cancelamento do evento | 4 (paralela) | [`features/F7-cancelamento`](features/F7-cancelamento) |
| F8 | Painel do evento | 4 (paralela) | [`features/F8-painel`](features/F8-painel) |

### PRs da onda paralela

Cada linha é uma feature entregue em worktree próprio, na sua branch, com portas de
compose próprias. As janelas de commit **se sobrepõem** — é isso que mostra que as
features de uma onda foram feitas ao mesmo tempo, e não uma depois da outra.

| Onda | Feature | PR | Primeiro commit | Último commit |
|---|---|---|---|---|
| 1 | F1 | [#1](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/1) | `2769902` 20:42:48 | `9fdb122` 20:46:06 |
| 1 | F2 | [#2](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/2) | `2e34e59` 20:41:29 | `429468a` 20:44:35 |
| 1 | F3 | [#3](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/3) | `1eec272` 20:43:01 | `055d945` 20:46:23 |
| 3 | F5 | [#6](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/6) | `7c24bdc` 21:00:16 | `bce5d2d` 21:04:44 |
| 3 | F6 | [#7](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/7) | `f63261b` 21:00:02 | `e80cb34` 21:07:17 |
| 4 | F7 | [#9](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/9) | `0556e47` 21:27:44 | `9e5d6d4` 21:34:48 |
| 4 | F8 | [#10](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/10) | `b7d6326` 21:27:33 | `497a4e2` 21:34:09 |

A F4 (onda 2) rodou sozinha, porque depende do alicerce que a onda 1 estabeleceu:
[PR #5](https://github.com/rodrigo-silva-github/mba-desafio-catraca/pull/5).

Além das oito features, a entrega tem PRs de alcance — de alicerce, de integração, de
harness e de contrato. Todas estão em [`docs/estado.json`](docs/estado.json), em
`pullRequestsDeAlcance`, com o que motivou cada uma.

---

## Decisões

As decisões completas estão em [`docs/adr/`](docs/adr/); as três que o brief cobra no
README estão aqui em resumo.

### Stack, e por quê

**Python 3.12 + FastAPI** com **Postgres 17** e **HTML renderizado no servidor**
(Jinja2), tudo em containers do `docker compose`. O acesso ao banco é **SQL explícito
com psycopg 3, sem ORM** — porque a regra que derrubou a primeira tentativa (R07) é uma
regra sobre *transação*, e transação é uma coisa que se escreve, não que se configura.
A máquina do avaliador precisa apenas de **Docker**: o runtime vive na imagem, e o
código é montado do checkout (`./app:/srv/app:ro`), o que também faz o rebuild de uma
onda paralela em worktree custar segundos. Vitrine, página de gestão e API de parceiros
são o mesmo processo — `$WEB` e `$API` são o mesmo host, e a API vive sob
`/api/partner`. Detalhes e alternativas descartadas: [ADR 0001](docs/adr/0001-stack-e-ambiente.md).

### Como R07 foi garantida sob concorrência

**As vagas ocupadas são derivadas** — contagem de ingressos `pending` + `confirmed` na
tabela `ingressos` —, **nunca uma coluna contadora**. E a compra roda em uma transação
que **trava a linha do evento** antes de contar e de inserir:

```sql
select * from eventos where id = %s for update;          -- serializa as compras DESTE evento
select count(*) from ingressos where evento_id = %s and status in ('pending','confirmed');
insert into ingressos (…, 'pending', …);                 -- só então
```

Contar e inserir na mesma transação travada é o que torna o overflow impossível por
construção: o pior caso é a compra esperar, nunca passar da lotação. O mesmo
`FOR UPDATE` é usado pelo cancelamento, de modo que cancelar e comprar não se cruzam.

**A prova é um teste, não um argumento.** `tests/test_concorrencia.py` dispara 30
compras simultâneas (threads) contra a API de parceiros em eventos novos de lotação 5 e
confere **as respostas HTTP e o banco**: exatamente 5 `202`, 25 `409`, `availableSeats`
0. São três rodadas, porque rajada que passa uma vez não prova nada. Racional completo
em [ADR 0002](docs/adr/0002-r07-sob-concorrencia.md).

### Como a resposta assíncrona do gateway foi implementada

O gateway é um **processo separado** (`gateway/`, serviço `gateway` do compose, porta
8099), e não uma função dentro do produto — se ele fosse código de casa, a assincronia
seria uma promessa do próprio código que a deveria cumprir. O produto:

1. cria o ingresso **`pending`** e responde ao comprador **sem esperar** (R06);
2. **depois** pede a cobrança a `POST /cobrancas`, que responde `202` na hora e agenda a
   decisão;
3. recebe a decisão em `POST /internos/pagamentos/callback` e só então move o ingresso
   para `confirmed` ou `declined` (R08).

O callback é **idempotente** e **não ressuscita ingresso de evento cancelado**: ele só
transiciona o que está `pending`, e o cancelamento (R11) já não deixa nenhum `pending`
para trás — é assim que "resposta que chegue depois não muda o status" vale sem prazo.
O produto nunca dorme e nunca decide pagamento; a assincronia é um fato observável (a
compra fica `pending` e o status muda sozinho alguns segundos depois). Em
[ADR 0003](docs/adr/0003-resposta-assincrona-do-gateway.md).

### Como a avaliação foi isolada do implementador

**Quem implementa não avalia** ([ADR 0004](docs/adr/0004-avaliacao-independente.md)).
Cada feature foi implementada por um agente em contexto isolado (recebe a spec, o plano,
o contrato e o código congelado — nunca a conversa de quem orquestra) e **avaliada por
um segundo agente, em subagente novo de contexto vazio**, que só recebe o brief, o PRD,
o contrato da feature e o endereço do ambiente. O relatório registra **data, commit
avaliado, ferramenta, modelo** e o veredito de cada item com evidência, e **nunca é
editado depois do commit que o criou** — o que se confere com um `git log` de um único
commit por relatório:

```bash
git log --format="%h %ad" --date=iso -- features/F5-api-parceiros/relatorios/
```

Item reprovado volta para correção **em PR nova** e gera **relatório novo**; o reprovado
fica onde está. Regressão **entre** features é pega pelo `tests/test_fluxo_do_avaliador.py`,
que roda o fluxo do brief inteiro dentro da suíte: cada feature tem os seus testes, mas foi
o encontro delas que derrubou a primeira tentativa do produto.

Ferramenta usada nesta entrega: **Hermes Agent** (subagentes de contexto isolado); o
modelo de cada execução está no cabeçalho do relatório correspondente.

**O que saiu das avaliações.** Oito features, **85 itens de contrato avaliados, 0
reprovados** em **cada uma das quatro rodadas**: a leva 1 (F1 a F4, contra `354bbaf`), a leva 2
(F5 a F8, contra `bc070c9`), a **terceira rodada** e a **quarta**, nascida da auditoria integral —
que levantou sete pendências, mexeu nos contratos das oito features e fez a contagem subir de 81
para 85 posições de item (X19 em F1 e em F4; X20 em F1 e em F2). O achado
mais útil não foi defeito do produto, foi defeito dos **próprios contratos**, que os
avaliadores encontraram porque os executaram como um estranho executaria. Um deles vale
como exemplo, porque era invisível lendo o contrato: os comandos gravavam a sessão em
`/tmp/orgA.txt` — o mesmo arquivo para todo mundo —, e três avaliadores rodando ao mesmo
tempo sobrescreviam o cookie uns dos outros. O sintoma apareceu como "a sessão deixou de
valer" no meio da avaliação, e podia muito bem ter sido lido como defeito de produto.
Corrigidos nas PRs #14 e #17, cada comando corrigido rodado de verdade antes do commit.

Depois do último merge, o fluxo foi rodado do zero, a partir de um clone limpo (`git clone` e
`./scripts/up.sh`, com as portas movidas — `WEB_PORT=8300` — para exercitar o caminho das
variáveis): **92 verificações, 0 falhas**, com o X13 provando pela referência exata da cobrança.
Os gates rodaram **duas vezes** em modo rápido, com três laços de CPU ocupando a máquina de 8
núcleos (carga 5,8–7,6 no início de cada uma): **151 testes** nas duas, em 3:30 e 3:31. E, depois
de derrubar, nenhuma porta respondendo e nenhum container do projeto vivo. Um terceiro momento veio depois, com
a auditoria externa: os defeitos de produto que ela levantara foram **reproduzidos** antes
de corrigidos, e as lacunas de verificação dos contratos foram fechadas — está em
[`docs/evidencias/auditoria-externa-validada.md`](docs/evidencias/auditoria-externa-validada.md).
A **terceira rodada de avaliação** nasceu do achado mais consequente da auditoria: os
relatórios existentes atestavam commits anteriores às correções de contrato, e a regra do
brief pede o relatório mais recente aprovando o contrato **vigente**. Rodou com oito
avaliadores de contexto vazio, um por feature, e o mesmo mecanismo funcionou ao contrário
também: a correção do contrato do F1 errou na primeira tentativa, a reavaliação reprovou dois
itens — com o produto certo nos dois — e isso gerou correção nova e terceira avaliação do F1.
As saídas cruas das levas de
avaliação e dessa verificação estão em
[`docs/evidencias/avaliacao-e-verificacao-final.md`](docs/evidencias/avaliacao-e-verificacao-final.md).

A **quarta rodada** veio da auditoria integral, que levantou sete pendências — entre elas duas
arestas que o PRD não declarava (F1→F4 e F2→F1) e três comandos de contrato que não observavam o
que prometiam. Todas corrigidas na PR #25, com dois critérios novos (X19 e X20) e a medição do X05
definida pelo intervalo que o produto persiste (`resposta_do_gateway_em − criado_em`). A rodada
rodou com oito avaliadores de contexto vazio, em worktrees isolados, e fechou com **85 itens
aprovados, 0 reprovados**. F1 e F4 foram avaliados duas vezes: os dois critérios novos tinham sido
escritos no fim do contrato sem criarem o evento que a própria pré-condição pedia, e o evento que
eles usavam já havia sido cancelado ou estava em outra lotação — o produto estava certo nas duas
vezes, e a correção (PRs #26 e #27) gerou a rodada 5, com o mesmo veredito e agora rodando ao pé
da letra. Está em
[`docs/evidencias/auditoria-integral-validada.md`](docs/evidencias/auditoria-integral-validada.md).

### Sobre o harness

Três comandos, nenhum passo manual ([ADR 0005](docs/adr/0005-modos-do-harness.md)): o
**modo padrão** (`GATEWAY_SPEED=normal`) segue a tabela de atrasos do brief e é o que o
avaliador usa; os **gates** sobem um ambiente isolado (projeto, portas e volumes
próprios) com o gateway em **modo rápido** — que divide o atraso por 10 e **não muda
nenhum veredicto** — e derrubam esse ambiente no fim, inclusive quando falham. O passo do fluxo
que observa a resposta tardia do cartão `0003` compra o cartão **rápido** primeiro, espera a
confirmação dele e só então compra o lento, cancelando em seguida: o intervalo entre a compra
lenta e o cancelamento passa a ser de uma requisição, e não do tempo que a máquina leva para
confirmar o outro ingresso — é o que mantém o gate determinístico com o atraso comprimido.

---

## Regras de entrega

- Um projeto por repositório: **este**.
- Tudo na branch `main`.
- Os PRs das ondas paralelas continuam visíveis no GitHub (as branches podem ser
  apagadas depois do merge).
- Nenhum relatório de avaliação foi alterado depois do commit que o criou.
