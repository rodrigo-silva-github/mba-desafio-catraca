# Relatório de avaliação — F2 (Contas, sessão e escopo de acesso) — Rodada 4

- **Data:** 2026-12-24 (UTC)
- **Commit avaliado:** `47139bedaf825106dca69e3ab411fa6bf9b74f52` (confirmado por `git rev-parse HEAD`)
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** `features/F2-contas/contrato.md`
- **Ambiente:** worktree `.worktrees/avaliacao-f2` (branch `avaliacao/f2-rodada-4`), projeto compose
  `catraca-av-f2`, produto em `http://localhost:8112` (API de parceiros no mesmo host, rotas
  `/api/partner`), gateway simulado em `http://localhost:8212`. Subida com o prefixo inline
  `WEB_PORT=8112 GATEWAY_PORTA=8212 DB_PORT=5512 COMPOSE_PROJECT_NAME=catraca-av-f2 ./scripts/up.sh`
  (seed carregada automaticamente; `GATEWAY_SPEED` no padrão `normal`). Portas do contrato
  `$WEB`/`$API`/`$GW` trocadas por 8112/8112/8212. Cookie jars privados em `/tmp/catraca-f2-*.txt`.

## Resumo

Os **11 itens** do contrato (F2-C1 a F2-C5, X01, X03, X10, X14, X18 e o novo **X20**) foram
**aprovados** — nenhum reprovado, nenhum pulado. Todos os comandos rodaram **como estão escritos** no
contrato, apenas com as portas do meu ambiente. O produto cumpre R13 em todas as bordas testadas:
dono `200`, outro organizador `404` sem vazar o nome do evento, participante `403` sem nenhum dado e
visitante `303 /entrar`. O **X20** confirma o ponto novo da rodada: o `404` de "evento de outro
organizador" é **idêntico** ao `404` de "id inexistente" (corpos byte a byte iguais) — a guarda trata
"não é meu" como "não existe". Nenhum item de TEMPO compõe este contrato, então não houve repetição
por carga.

> **Observação sobre a chave de API (não é defeito).** Os comandos usam `$KEY` no cabeçalho
> `X-Api-Key`. Algumas ferramentas desta máquina mascaram o valor e o exibem como `***`, com a aspa da
> linha parecendo quebrada. O arquivo está correto — usei `$KEY` como está e a API autenticou (a compra
> devolveu `202` e o `code` saiu normalmente). Registrado só para constar; **não** é defeito do
> repositório.

## Pré-requisitos (executados antes dos itens)

Sessões em cookie jars (`/tmp/catraca-f2-*.txt`), conforme o contrato:

```
login orgA: 303
login orgB: 303
login part: 303
```

Cada jar ficou com um `catraca_sessao` distinto (`bfxbgZF…`, `j-LG8vu0…`, `3FtvBBhb…`), confirmando
três identidades independentes.

`$E1` — o organizador A cria o evento; o `Location` do `303` traz `?recado=` no fim e o `sed` do
contrato corta a query:

```
location: /organizador/eventos/evt_eku7y4?recado=Evento+criado   (id extraído pelo sed)
E1=evt_eku7y4
publicar: 303
```

`$C1` — compra pela API de parceiros com o cartão `…0001` (`X-Api-Key: $KEY`); o `202` devolve o `code`:

```
202 body: {"ticketId":"tkt_rwz4gy","code":"R7YFFHVN","status":"pending"}
t=1s status=confirmed
T1=tkt_rwz4gy   C1=R7YFFHVN
```

Inspeção do banco: `docker compose exec -T db psql -U catraca -d catraca` (equivalente ao
`psql_catraca` do contrato), **sempre** com `COMPOSE_PROJECT_NAME=catraca-av-f2` passado inline (nunca
por `export`).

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
entrar senha errada: 200
--- cabeçalhos do POST /entrar (senha errada): procurando set-cookie
(nenhum set-cookie)
 count
-------
     1
(1 row)
```
(e-mail repetido → `400` e a contagem continua `1`; senha errada → re-render do formulário `200`
**sem nenhuma linha `set-cookie:`** — não autentica e não emite cookie de sessão)

### F2-C3 — Organizador da seed só vê os próprios eventos, inclusive pela URL direta
- **Veredito:** aprovado
- **Comando/efeito:** `GET /organizador/eventos/$E1` com o cookie de A e com o de B; `grep -c 'Jazz no Porão'`
- **Evidência:**
```
E1=evt_eku7y4
dono(orgA): 200
outro(orgB): 404
corpo orgB contem "Jazz no Porão": 0
```
(dono `200`; outro organizador `404` e o nome do evento **não** aparece no corpo)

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
POST /criar-conta papel=organizador: 303
    papel
--------------
 participante
(1 row)
```
(a rota de cadastro de organizador não existe; mesmo enviando `papel=organizador`, a conta nasce
`participante`)
- **Ponto verificado nesta rodada:** o **segundo** `curl` do contrato — o que envia `papel=organizador`
  — **termina com `-o /dev/null -w '%{http_code}\n'` e imprime o código** (`303`, acima). Rodei o
  comando exatamente como está no contrato. Se algum relatório anterior afirmou que esse comando "não
  tem `-w`" e "não imprime código algum", esse relatório anterior está incorreto: o contrato **tem** o
  `-w` e o `303` aparece. (Registro o que eu vi.)

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Veredito:** aprovado
- **Comando/efeito:** `grep -c 'name="nome"'` na gestão com o cookie do dono e deslogado
- **Evidência:**
```
orgA (dono) name="nome": 1
deslogado name="nome": 0
```
(logado como dono, o formulário de edição aparece; deslogado, nem o formulário) Depende de F1 na `main`.

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" do comprador)
- **Veredito:** aprovado
- **Comando/efeito:** a participante `ana+nova` (criada em F2-C1) compra `$E1` pela vitrine
  (`POST /eventos/$E1/compras`, formulário `cartao=4111111111111111` de 16 dígitos); `grep -c 'Jazz no Porão'`
  em `/meus-ingressos` do comprador e de outro participante
- **Evidência:**
```
compra vitrine POST /eventos/evt_eku7y4/compras: 303 -> /meus-ingressos?recado=Compra registrada.…
ana (comprador) ve "Jazz no Porão": 1
part (outro) ve "Jazz no Porão": 0
```
(o ingresso aparece só na lista de quem comprou) Depende de F4 (onda 2).

### X10 — E10 F2→F6 (organizador B não faz check-in no evento de A)
- **Veredito:** aprovado
- **Comando/efeito:** `$C1` é o ingresso confirmado de `$E1`; B tenta
  `POST /organizador/eventos/$E1/check-in`; `select check_in_em`
- **Evidência:**
```
E1=evt_eku7y4 C1=R7YFFHVN
orgB POST check-in: 404
  codigo  |  status   | check_in_em
----------+-----------+-------------
 R7YFFHVN | confirmed |
(1 row)
```
(B recebe `404`; `check_in_em` do ingresso de A continua `NULL`) Depende de F6 (onda 3).

### X14 — E14 F2→F7 (organizador B não cancela o evento de A)
- **Veredito:** aprovado
- **Comando/efeito:** B tenta `POST /organizador/eventos/$E1/cancelar`; `select status`
- **Evidência:**
```
E1=evt_eku7y4
orgB POST cancelar: 404
  status
-----------
 published
(1 row)
```
(B recebe `404`; o evento de A segue `published`) Depende de F7 (onda 4).

### X18 — E18 F2→F8 (organizador B não vê o painel de A)
- **Veredito:** aprovado
- **Comando/efeito:** B faz `GET /organizador/eventos/$E1`; `grep -Eic 'confirmados|receita'`
- **Evidência:**
```
orgB GET gestao: 404
orgB corpo (confirmados|receita): 0
```
(B não obtém nenhum número do painel de A, nem pela URL direta) Depende de F8 (onda 4).

### X20 — E20 F1→F2 (a guarda recorta o evento pelo carregamento de F1) — **item novo desta rodada**
- **Veredito:** aprovado
- **Comando/efeito:** B logado pede o evento **de A** e o **mesmo pedido para um id que não existe**;
  compara os dois `404` e as contagens do corpo
- **Evidência:**
```
B em evento de A (espera 404): 404
B corpo evento de A contem "Jazz no Porão": 0
B em id inexistente (espera 404): 404
--- comparação dos dois corpos
corpos IDENTICOS
--- primeiro bloco de cada corpo
<title>Não encontrado · Catraca</title>   (os dois)
```
(os dois pedidos de B respondem `404`, **iguais entre si** — os corpos são byte a byte idênticos — e o
corpo não traz o nome do evento. É o `404` — e não `403` — que mostra que a guarda pergunta o evento a
F1 e trata "não é meu" como "não existe", sem revelar que o recurso existe.) Depende de F1 (onda 1).

## Testes automatizados (evidência adicional, executada por mim)

Suíte da feature contra o ambiente de verdade (sem mock):

```
cd .worktrees/avaliacao-f2 && COMPOSE_PROJECT_NAME=catraca-av-f2 \
  docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes/test_f2_contas.py
...
............................                                             [100%]
28 passed in 1.95s
```

## Itens não verificáveis por comando

- **"O cadastro de organizador não existe" (F2-C5).** Verificado por varredura de seis rotas
  candidatas — todas `404`:
```
/cadastro-organizador          -> 404
/organizador/cadastro          -> 404
/criar-conta-organizador       -> 404
/registrar-organizador         -> 404
/organizador/criar-conta       -> 404
/organizador/novo              -> 404
```
  e por inspeção de `app/catraca/features/contas/rotas.py` (F2): só existem `/entrar` (GET/POST),
  `/criar-conta` (GET/POST) e `/sair` (POST) — nenhuma rota de cadastro de organizador.
- **"A senha está hasheada".** Verificado no banco (12 contas; as `ana+<hex>@example.com` vieram da
  suíte que rodou contra o ambiente vivo, ver regra 8): todas com `hash_pbkdf2 = t` e
  `contem_senha_clara = f` nos dois testes de senha em claro. Amostra do prefixo: `pbkdf2_sha256$24`.
  A senha em claro não aparece em nenhuma linha.
- **"A sessão persiste entre recarregamentos".** Verificado reusando os mesmos cookie jars em dezenas
  de chamadas seguidas ao longo de todo o contrato (as identidades A/B/participante mantiveram o papel
  correto até o fim; 3 chamadas repetidas seguidas ao evento de A responderam `200/200/200`). A
  validade de 7 dias aparece no `Set-Cookie`.
- **Higiene do cookie (não é critério do PRD).** O `Set-Cookie` de `/entrar` traz `HttpOnly`,
  `Max-Age=604800`, `Path=/` e `SameSite=lax`:
```
set-cookie: catraca_sessao=…; HttpOnly; Max-Age=604800; Path=/; SameSite=lax
```

## Achados fora do contrato

1. **F2-C5 — o contrato tem o `-w` e imprime o código.** O comando que envia `papel=organizador`
   termina em `-o /dev/null -w '%{http_code}\n'` e imprime `303`. Um relatório anterior afirmou o
   contrário (que o comando não tinha `-w` e não imprimia código); esse relatório anterior é que está
   errado. O contrato, como está, permite arquivar o código HTTP sem nenhuma adaptação.

2. **X20 fecha o recorte sem vazar existência.** Os corpos do `404` de "evento de outro organizador" e
   do `404` de "id inexistente" são **idênticos** — a assimetria `403` vs `404` não existe. Bom sinal
   de R13/R04.

3. **Sem defeito de produto nos itens avaliados.** Os 11 itens responderam exatamente como o contrato
   esperava, na primeira execução de cada comando. Nenhum item de TEMPO neste contrato, então não
   houve repetição por carga.

4. **Poluição do banco pela suíte (esperada, não é defeito).** Como o teste roda contra o ambiente de
   verdade, a suíte `test_f2_contas.py` criou contas `ana+<hex>@example.com` no banco vivo (visíveis no
   `select` do item de hashing). É o comportamento previsto pela regra 8 do projeto (teste contra o
   ambiente, sem mock).
