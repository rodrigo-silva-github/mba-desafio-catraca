# Relatório de avaliação — F2 (Contas, sessão e escopo de acesso)

- **Data:** 2026-12-23 (UTC)
- **Commit avaliado:** 48dacb5e79d78f8b0e1f1b26b6e3cfa2f0f91895 (confirmado por `git rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F2-contas/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f2`, projeto compose `catraca-av2`, produto em
  `http://localhost:8112` (API de parceiros no mesmo host, rotas `/api/partner`), gateway simulado em
  `http://localhost:8212`, `GATEWAY_SPEED=normal`. Subida com
  `WEB_PORT=8112 GATEWAY_PORTA=8212 DB_PORT=5512 COMPOSE_PROJECT_NAME=catraca-av2 GATEWAY_SPEED=normal docker compose up -d --build --wait`
  (seed carregada automaticamente). Portas do contrato `$WEB`/`$API`/`$GW` trocadas por 8112/8112/8212.

## Resumo

Os **10 itens** do contrato (F2-C1 a F2-C5, X01, X03, X10, X14, X18) foram **aprovados** — nenhum
reprovado e nenhum deixado de executar. Todos os comandos rodaram **como estão escritos** no contrato,
apenas com as portas do meu ambiente. A suíte da feature passa (**28 passed**). O produto cumpre R13 em
todas as bordas testadas: dono `200`, outro organizador `404` sem vazar o nome do evento, participante
`403` sem nenhum dado e visitante `303 /entrar`; a rota de cadastro de organizador não existe (`404` em
seis variantes) e o `papel` enviado no formulário é ignorado (nasce sempre `participante`).

**Contexto de terceiro (não fui eu):** os gates do projeto — lint limpo + **151 testes** — foram rodados
pelo coordenador no commit `618c546`, antes deste. Não os reexecutei: a instrução do coordenador proíbe
rodar `./scripts/gates.sh` em paralelo (cinco suítes ao mesmo tempo derrubam a máquina). Registro como
fato de terceiro, não como verificação minha.

## Prerequisitos (executados antes dos itens)

Sessões em cookie jars (`/tmp/catraca-f2-*.txt`), conforme o contrato:

```
login orgA: 303
login orgB: 303
login part: 303
```

Cada jar ficou com um `catraca_sessao` distinto (tokens diferentes), confirmando três identidades
independentes.

`$E1` — o organizador A cria o evento; o `Location` do `303` traz `?recado=` no fim e o `sed` do
contrato corta a query:

```
location: /organizador/eventos/evt_9meq6z?recado=Evento+criado
E1=evt_9meq6z
publicar: 303
```

`$C1` — compra pela API de parceiros com o cartão `…0001` (`X-Api-Key: $KEY`); o `202` devolve o `code`:

```
202 body: {"ticketId":"tkt_pnzun2","code":"YDSZRW3S","status":"pending"}
T1=tkt_pnzun2
C1=YDSZRW3S
t=1s status=pending
t=2s status=pending
t=3s status=pending
t=4s status=confirmed
```

O `Location` com `?recado=` foi mesmo cortado (o contrato corrigiu o defeito da rodada anterior, em que
`$E1`/`$C1` não eram definidos): com `E1=evt_9meq6z` o publicar deu `303` (não `405`) e a compra pela API
reconheceu o evento.

> **Observação sobre a chave (não é defeito).** Os comandos usam `$KEY` no cabeçalho `X-Api-Key`. Algumas
> ferramentas desta máquina mascaram o valor e o exibem como `***`, com a aspa da linha parecendo
> quebrada. O arquivo está correto — usei `$KEY` como está e a API autenticou (a compra devolveu `202` e
> o `code` saiu normalmente).

Inspeção do banco: usei `psql_catraca` via `docker compose exec -T db psql -U catraca -d catraca`
(equivalente ao do contrato; o `COMPOSE_PROJECT_NAME=catraca-av2` foi passado inline, nunca por export).

## Item a item

### F2-C1 — Participante cria conta e passa a ver "Meus ingressos"
- **Veredito:** aprovado
- **Comando/efeito:** `POST /criar-conta` (nome/email/senha) → `GET /meus-ingressos` → `select papel`
- **Evidência:**
```
criar-conta: 303
meus-ingressos: 200
    papel
--------------
 participante
(1 row)
```
(cadastro devolve `303` já logado; `/meus-ingressos` responde `200`; o papel no banco é `participante`)

### F2-C2 — E-mail não se repete; senha errada não autentica
- **Veredito:** aprovado
- **Comando/efeito:** `POST /criar-conta` com o mesmo e-mail → `POST /entrar` com senha errada → `count(*)`
- **Evidência:**
```
criar-conta repetido: 400
HTTP/1.1 200 OK
entrar senha errada: 200
 count
-------
     1
(1 row)
```
(e-mail repetido → `400`; senha errada → re-render do formulário `200`. A captura de cabeçalhos com
`-D -` do `POST /entrar` **não traz nenhuma linha `set-cookie:`** — ou seja, não autentica e não emite
cookie de sessão. A contagem continua `1`.)

### F2-C3 — Organizador da seed só vê os próprios eventos, inclusive pela URL direta
- **Veredito:** aprovado
- **Comando/efeito:** `GET /organizador/eventos/$E1` com o cookie de A e com o de B; `grep -c 'Jazz no Porão'`
- **Evidência:**
```
E1=evt_9meq6z
dono(orgA): 200
outro(orgB): 404
corpo orgB contem "Jazz no Porão": 0
```
(dono `200`; outro organizador `404` e o nome do evento não aparece no corpo)

### F2-C4 — Participante e visitante não acessam a área de organizador
- **Veredito:** aprovado
- **Comando/efeito:** `GET /organizador/eventos/$E1` sem sessão e com a sessão do participante
- **Evidência:**
```
visitante: 303 http://localhost:8112/entrar?erro=Entre+para+continuar
participante: 403
corpo participante contem "Jazz no Porão": 0
```
(visitante → `303` para `/entrar`; participante → `403` sem nenhum dado do evento no corpo)

### F2-C5 — Não existe cadastro de organizador
- **Veredito:** aprovado
- **Comando/efeito:** `GET /cadastro-organizador`; `POST /criar-conta` com `papel=organizador`; `select papel`
- **Evidência:**
```
GET /cadastro-organizador: 404
(+ -w que o contrato omite) POST /criar-conta papel=organizador: 303
    papel
--------------
 participante
(1 row)
```
(a rota de cadastro de organizador não existe; mesmo enviando `papel=organizador`, a conta nasce
`participante`. O segundo `curl` do contrato não tem `-w` — acrescentei `-w` para registrar o `303`; é a
mesma defícil de contrato já apontada na rodada anterior.)

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Veredito:** aprovado
- **Comando/efeito:** `grep -c 'name="nome"'` na gestão com o cookie do dono e deslogado
- **Evidência:**
```
orgA (dono) name="nome": 1
deslogado name="nome": 0
deslogado "Jazz no Porão": 0
```
(logado como dono, o formulário de edição aparece; deslogado, nem o formulário nem o nome do evento)

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" do comprador)
- **Veredito:** aprovado
- **Comando/efeito:** a participante `ana+nova` (criada em F2-C1) compra `$E1` pela vitrine
  (`POST /eventos/$E1/compras`); `grep -c 'Jazz no Porão'` em `/meus-ingressos` do comprador e de outro
  participante
- **Evidência:**
```
compra vitrine POST /eventos/evt_9meq6z/compras: 303
ana (comprador) ve "Jazz no Porão": 1
part (outro) ve "Jazz no Porão": 0
```
(o ingresso aparece só na lista de quem comprou. Sondagem extra: `GET /eventos/$E1` devolve `404`, mas
isso **não é defeito** — não existe rota pública `GET /eventos/{id}` neste commit; a vitrine é a listagem
`/` e a compra é um `POST /eventos/{id}/compras`, como o próprio contrato usa.)

### X10 — E10 F2→F6 (organizador B não faz check-in no evento de A)
- **Veredito:** aprovado
- **Comando/efeito:** `$C1` é o ingresso confirmado de `$E1`; B tenta
  `POST /organizador/eventos/$E1/check-in`; `select check_in_em`
- **Evidência:**
```
E1=evt_9meq6z C1=YDSZRW3S
orgB POST check-in: 404
  codigo  |  status   | check_in_em
----------+-----------+-------------
 YDSZRW3S | confirmed | 
(1 row)
```
(B recebe `404`; `check_in_em` do ingresso de A continua `NULL`)

### X14 — E14 F2→F7 (organizador B não cancela o evento de A)
- **Veredito:** aprovado
- **Comando/efeito:** B tenta `POST /organizador/eventos/$E1/cancelar`; `select status`
- **Evidência:**
```
E1=evt_9meq6z
orgB POST cancelar: 404
  status
-----------
 published
(1 row)
```
(B recebe `404`; o evento de A segue `published`)

### X18 — E18 F2→F8 (organizador B não vê o painel de A)
- **Veredito:** aprovado
- **Comando/efeito:** B faz `GET /organizador/eventos/$E1`; `grep -Eic 'confirmados|receita'`
- **Evidência:**
```
orgB GET gestao: 404
orgB corpo (confirmados|receita): 0
```
(B não obtém nenhum número do painel de A, nem pela URL direta)

## Testes automatizados (evidência adicional, executada por mim)

Suíte da feature contra o ambiente de verdade (sem mock):

```
cd .worktrees/avaliacao-f2 && COMPOSE_PROJECT_NAME=catraca-av2 docker compose --profile testes \
  run --rm --no-deps testes pytest -q -p no:cacheprovider /testes/test_f2_contas.py
...
............................                                             [100%]
28 passed in 4.33s
```

Os gates do projeto (**lint limpo + 151 testes**) foram rodados pelo **coordenador** no commit `618c546`
— registro como contexto de terceiro, não como minha verificação. Não rodei `./scripts/gates.sh`.

## Itens não verificáveis por comando

- **"O cadastro de organizador não existe" (F2-C5).** Verificado por varredura de seis rotas candidatas
  — todas `404`:
```
/cadastro-organizador -> 404
/organizador/cadastro -> 404
/criar-conta-organizador -> 404
/registrar-organizador -> 404
/organizador/criar-conta -> 404
/organizador/novo -> 404
```
  e por inspeção de `app/catraca/features/contas/rotas.py` (F2): só existem `/entrar` (GET/POST),
  `/criar-conta` (GET/POST) e `/sair` (POST) — nenhuma rota de cadastro de organizador.
- **"A senha está hasheada".** Verificado no banco:
```
 ana.organizadora@catraca.dev   | t | 0 | 0
 bruno.organizador@catraca.dev  | t | 0 | 0
 paula.participante@catraca.dev | t | 0 | 0
 ... (todas as contas com tem_hash=t, pos_org=0, pos_part=0)
   prefixo_hash
------------------
 pbkdf2_sha256$24
```
  o hash é `pbkdf2_sha256` e a senha em claro não aparece em nenhuma linha (`position(...) = 0`).
- **"A sessão persiste entre recarregamentos".** Verificado reusando os mesmos cookie jars em dezenas de
  chamadas seguidas ao longo de todo o contrato (as identidades A/B/participante mantiveram o papel
  correto até o fim). A validade de 7 dias aparece no `Set-Cookie` (`Max-Age=604800`).
- **Higiene do cookie (não é critério do PRD).** O `Set-Cookie` de `/entrar` traz `HttpOnly`,
  `Max-Age=604800`, `Path=/` e `SameSite=lax`:
```
set-cookie: catraca_sessao=...; HttpOnly; Max-Age=604800; Path=/; SameSite=lax
```

## Achados fora do contrato

1. **O contrato corrigiu o defeito da rodada anterior.** Agora ele define `$E1` (criação pela interface +
   corte do `?recado=` no `Location`) e `$C1` (compra pela API + `code` do `202`). Executei os comandos
   como estão e funcionaram de primeira — o id saiu `evt_9meq6z`, o publicar deu `303` e a compra pela API
   reconheceu o evento.

2. **Cookie jars fixos em `/tmp/catraca-f2-*.txt`.** Nesta rodada **não houve colisão** (os três logins
   deram `303` e as identidades se comportaram corretamente do início ao fim). Ainda assim, o caminho é
   global: se outra execução simultânea de F2 na mesma máquina usar os mesmos arquivos, a corrida pode
   reaparecer (foi o que a rodada anterior observou). Recomendo caminho por ambiente (`mktemp -d`) — não é
   defeito do produto.

3. **F2-C5 — o segundo `curl` não tem `-w`.** O contrato pede arquivar "os códigos HTTP", mas o comando
   que envia `papel=organizador` só faz `-o /dev/null` sem `-w`, então não imprime código algum. Registrei
   o `303` acrescentando `-w` eu mesmo (mesma observação da rodada anterior; segue sem correção).

4. **Poluição do banco pela suíte (esperada, não é defeito).** Como o teste roda contra o ambiente de
   verdade, a suíte `test_f2_contas.py` criou contas `ana+<hex>@example.com` no banco vivo (vi-as no
   `select` do passo 2). É o comportamento previsto pela regra 8 do projeto (teste contra o ambiente, sem
   mock).

5. **Sem defeito de produto nos itens avaliados.** Diferente da rodada anterior, não observei nenhuma
   anomalia atribuível ao produto nem à colisão de cookie jars: todos os 10 itens responderam exatamente
   como o contrato esperava, na primeira execução de cada comando.
