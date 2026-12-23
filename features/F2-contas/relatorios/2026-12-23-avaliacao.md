# Relatório de avaliação — F2 (Contas, sessão e escopo de acesso)

- **Data:** 2026-12-23
- **Commit avaliado:** 354bbafc0e75e0d86d04cce6e21ee3adeabb052b
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F2-contas/contrato.md
- **Ambiente:** worktree `.worktrees/avaliacao-f2`, projeto compose `catraca-aval-f2`, produto em http://localhost:8322 (gateway em http://localhost:8422, modo padrão)

## Resumo

Os **10 itens** do contrato (F2-C1 a F2-C5, X01, X03, X10, X14, X18) foram **aprovados** — nenhum
reprovado. A suíte da feature passa (**28 passed**) e a suíte inteira também (**148 passed em 155 s**),
contra o ambiente de verdade, sem mock. O produto cumpre R13 em todas as bordas testadas: dono `200`,
outro organizador `404` sem vazar nome, participante `403` sem dado, visitante `303 /entrar`; nenhuma
rota de cadastro de organizador existe e o `papel` do formulário é ignorado. O que mais importa não está
no produto e sim no **contrato**: ele referencia `$E1` e `$C1` sem nunca definir de onde vêm, e usa
caminhos fixos de cookie jar (`/tmp/orgA.txt`) que **colidem entre avaliadores paralelos** — durante esta
execução, `/tmp/orgA.txt` foi sobrescrito por outro processo e a primeira rodada de F2-C3/C4 devolveu
`303` em vez de `200`/`404`, sem nenhum defeito do produto.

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
(cadastro devolve `303` já logado, `/meus-ingressos` responde `200` — a rota de F4 existe neste commit — e o papel no banco é `participante`)

### F2-C2 — E-mail não se repete; senha errada não autentica
- **Veredito:** aprovado
- **Comando/efeito:** `POST /criar-conta` com o mesmo e-mail → `POST /entrar` com senha errada → `count(*)`
- **Evidência:**
```
criar-conta repetido: 400
entrar senha errada: 200
 count
-------
     1
(1 row)
```
(e-mail repetido → `400`; senha errada → re-render do formulário `200` **sem** cookie de sessão; a contagem continua `1`)

### F2-C3 — Organizador da seed só vê os próprios eventos, inclusive pela URL direta
- **Veredito:** aprovado
- **Comando/efeito:** `GET /organizador/eventos/$E1` com o cookie de A e com o de B; `grep -c 'Jazz no Porão'`
- **Evidência:**
```
E1=evt_hz3kw8
dono(orgA): 200
outro(orgB): 404
corpo orgB contem "Jazz no Porao": 0
```
(dono `200`; outro organizador `404` e o nome do evento não aparece no corpo)

### F2-C4 — Participante e visitante não acessam a área de organizador
- **Veredito:** aprovado
- **Comando/efeito:** `GET /organizador/eventos/$E1` sem sessão e com a sessão do participante
- **Evidência:**
```
visitante: 303 http://localhost:8322/entrar?erro=Entre+para+continuar
participante: 403
corpo participante contem "Jazz no Porao": 0
```
(visitante → `303` para `/entrar`; participante → `403` sem nenhum dado do evento no corpo)

### F2-C5 — Não existe cadastro de organizador
- **Veredito:** aprovado
- **Comando/efeito:** `GET /cadastro-organizador`; `POST /criar-conta` com `papel=organizador`; `select papel`
- **Evidência:**
```
cadastro-organizador: 404
criar-conta com papel=organizador: 303
    papel
--------------
 participante
(1 row)
```
(a rota não existe; mesmo enviando `papel=organizador`, a conta nasce `participante`)

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Veredito:** aprovado
- **Comando/efeito:** `grep -c 'name="nome"'` na gestão com o cookie do dono e deslogado
- **Evidência:**
```
orgA (dono) name="nome": 1
deslogado name="nome": 0
deslogado "Jazz no Porao": 0
```
(logado como dono, o formulário de edição aparece; deslogado, nem o formulário nem o nome do evento)

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" do comprador)
- **Veredito:** aprovado
- **Comando/efeito:** participante criado agora compra `E1` na vitrine (`POST /eventos/$E1/compras`); `grep -c 'Jazz no Porão'` em `/meus-ingressos` do comprador e de outro participante
- **Evidência:**
```
criar-conta nova (ana+nova1798062323@example.com): 303
compra na vitrine: 303
nova (comprador) ve "Jazz no Porao": 1
part (outro) ve "Jazz no Porao": 0
```
(o ingresso aparece só na lista de quem comprou)

### X10 — E10 F2→F6 (organizador B não faz check-in no evento de A)
- **Veredito:** aprovado
- **Comando/efeito:** ingresso confirmado de `E1` obtido pela API de parceiros (`C1`); B tenta `POST .../check-in`; `select check_in_em`
- **Evidência:**
```
resposta da compra API: {"ticketId":"tkt_yh9u7x","code":"X2CNNY8S","status":"pending"}
C1=X2CNNY8S ticketId=tkt_yh9u7x
status final do ingresso: confirmed
orgB check-in: 404
  codigo  |  status   | check_in_em
----------+-----------+-------------
 X2CNNY8S | confirmed |
(1 row)
```
(B recebe `404` e `check_in_em` continua `NULL`)

### X14 — E14 F2→F7 (organizador B não cancela o evento de A)
- **Veredito:** aprovado
- **Comando/efeito:** B tenta `POST /organizador/eventos/$E1/cancelar`; `select status`
- **Evidência:**
```
orgB cancelar: 404
  status
----------
 published
(1 row)
```
(B recebe `404`; o evento de A segue `published`)

### X18 — E18 F2→F8 (organizador B não vê o painel de A)
- **Veredito:** aprovado
- **Comando/efeito:** B faz `GET /organizador/eventos/$E1`; `grep -Eic 'confirmados|receita'`
- **Evidência:**
```
orgB gestao: 404
orgB corpo contem confirmados/receita: 0
```
(B não obtém nenhum número do painel de A)

## Testes automatizados (evidência adicional)

- **Suíte da feature** (`docker compose --profile testes run --rm testes pytest -q /testes/test_f2_contas.py`):
```
............................                                             [100%]
28 passed in 2.28s
```
- **Suíte inteira** (`... pytest -q /testes`):
```
........................................................................ [ 48%]
........................................................................ [ 97%]
....                                                                     [100%]
148 passed in 155.04s (0:02:35)
```

## Itens não verificáveis por comando

O próprio contrato lista o que não tem comando próprio; o que consegui verificar por outro caminho:

- **"O cadastro de organizador não existe" (F2-C5).** Verificado por varredura de rotas candidatas
  (todas `404`): `/cadastro-organizador`, `/organizador/cadastro`, `/criar-conta-organizador`,
  `/registrar-organizador`, `/organizador/criar-conta`, `/organizador/novo`. E por inspeção do arquivo de
  rotas (`grep` em `contas/rotas.py` e `eventos/rotas.py`): nenhuma rota de cadastro de organizador.
- **"A senha está hasheada".** Verificado no banco:
  `pbkdf2_sha256$240000$…` e `position('organizador123' in senha_hash) = 0` para os dois organizadores —
  a senha em claro não aparece no hash.
- **"A sessão persiste entre recarregamentos".** Verificado reusando o cookie jar em chamadas seguidas ao
  longo de todo o contrato. A validade de 7 dias aparece no `Set-Cookie`: `Max-Age=604800`.
- **Higiene do cookie (não é critério do PRD).** O `Set-Cookie` de `/entrar` traz `HttpOnly`, `SameSite=lax`
  e `Path=/`.

## Achados fora do contrato

1. **Defeito do contrato — `$E1` e `$C1` nunca são definidos.** O contrato usa `$E1` ("Jazz no Porão") em
   F2-C3/C4, X01, X03, X10, X14 e X18, e `$C1` em X10, mas **não dá nenhum comando para criar `E1` nem para
   obter `C1`**, e a seed **não cria evento nenhum** (`seed.py` só cria os três usuários). Tive de criar
   `E1` pela tela do organizador A (`POST /organizador/eventos`) e obter `C1` comprando pela API de
   parceiros. Sem esses passos, os itens de escopo são inexecutáveis "como estão escritos".

2. **Defeito do contrato — caminhos fixos de cookie jar colidem entre avaliadores paralelos.** Os
   pré-requisitos gravam as sessões em `/tmp/orgA.txt`, `/tmp/orgB.txt`, `/tmp/part.txt` — caminhos
   globais, compartilhados por qualquer outro subagente no mesmo host. Na primeira execução de F2-C3/C4, o
   `curl` leu um cookie que **não existia no banco deste ambiente** (token estrangeiro): `/tmp/orgA.txt`
   tinha `mtime` 21:44:37, escrito por outro processo durante a minha rodada. Resultado observado:

   ```
   dono(orgA): 303          # esperado 200
   outro(orgB): 303         # esperado 404
   participante: 303        # esperado 403
   ```

   Não é defeito do produto: refazendo o login **dentro da mesma chamada** (ou usando um diretório
   privado), tudo responde `200`/`404`/`403` como esperado. Recomendação ao contrato: usar caminhos por
   ambiente (p. ex. `$TMPDIR` do avaliador ou um `mktemp -d`) em vez de `/tmp/orgA.txt` fixo.

3. **F2-C5 — o segundo `curl` não tem `-w`.** O contrato pede arquivar "os códigos HTTP", mas o comando que
   envia `papel=organizador` só faz `-o /dev/null` sem `-w`, então não imprime código algum; só o `select`
   do banco dá evidência. (Registrei o `303` acrescentando `-w` eu mesmo.)

4. **Comentário desatualizado no teste em relação ao commit avaliado.** `tests/test_f2_contas.py` traz uma
   "Nota de alicerce" dizendo que `main.py` (congelado) devolve a página de `403`/`404` **com status 200**
   e que os testes `integra` só passariam após uma correção de alicerce. No commit avaliado (354bbaf)
   `main.py` **já** passa `status_code=exc.status_http` para `web.pagina`, então os `integra` passam
   (28 passed). A nota está velha — vale atualizá-la.

5. **Comportamento de borda observado (correto, mas não é item do contrato).** Sondagens extras de R13 que
   também recusam o organizador B sobre o evento de A: `editar` → `404`, `publicar` → `404`, e a lista
   `/organizador/eventos` de B **não** mostra "Jazz no Porão" (0 ocorrências; a lista de A mostra 13). O
   nome/lotação/status do evento de A permanecem intactos após as tentativas de B. Cookie de sessão
   inválido → `303 /entrar` (visitante). Organizador em `/meus-ingressos` → `403`; visitante em
   `/meus-ingressos` → `303 /entrar`.

6. **Observação de método (não é defeito).** O contrato abre F2-C2 esperando o formulário "re-renderizado"
   com `200`. O produto faz isso, mas o faz devolvendo o `entrar.html` com `erro="E-mail ou senha
   incorretos"` — coerente com a spec (decisão 5), sem vazar a existência do e-mail.
