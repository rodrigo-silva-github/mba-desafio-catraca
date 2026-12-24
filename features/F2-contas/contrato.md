# Contrato — F2 Contas, sessão e escopo

- **Onda:** 1
- **Provê:** cadastro de participante, login, logout, sessão persistida (`contas.servico`:
  `criar_conta_participante`, `autenticar`, `usuario_atual`, `iniciar_sessao`, `encerrar_sessao`) e as
  guardas `exigir_participante` / `exigir_organizador` / `exigir_evento_do_organizador`
  (`contas.guardas`) — o recorte por organizador de R13 reutilizável.
- **Consome:** nada (base de identidade). Lê `eventos.servico.carregar_evento` (F1) dentro de
  `exigir_evento_do_organizador`.
- **Relações cobertas:** E01, E03, E10, E14, E18, E20 (itens X01, X03, X10, X14, X18, X20 abaixo).

## Pré-requisitos de ambiente

1. Subir tudo com a seed:
   ```
   ./scripts/up.sh
   ```
2. Endereços e credenciais (do README):
   ```
   WEB=http://localhost:8000
   API=http://localhost:8000
   KEY=catraca-parceiro-local                                  # chave de parceiro (X-Api-Key)
   ORG_A_EMAIL=ana.organizadora@catraca.dev; ORG_A_SENHA=organizador123
   ORG_B_EMAIL=bruno.organizador@catraca.dev; ORG_B_SENHA=organizador123
   PART_EMAIL=paula.participante@catraca.dev;  PART_SENHA=participante123
   ```
3. Sessões em cookie jars (usadas nos itens):
   ```
   curl -s -c /tmp/catraca-f2-orgA.txt -b /tmp/catraca-f2-orgA.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$ORG_A_EMAIL" --data-urlencode "senha=$ORG_A_SENHA" -o /dev/null
   curl -s -c /tmp/catraca-f2-orgB.txt -b /tmp/catraca-f2-orgB.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$ORG_B_EMAIL" --data-urlencode "senha=$ORG_B_SENHA" -o /dev/null
   curl -s -c /tmp/catraca-f2-part.txt -b /tmp/catraca-f2-part.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null
   ```
   Os arquivos de cookie (`/tmp/catraca-f2-*.txt`) são **privados desta feature de propósito**: assim
   a avaliação de F2 não colide com a de outra feature — nem com outra execução de F2 — rodando ao
   mesmo tempo na mesma máquina.
4. **De onde vêm `$E1` e `$C1`** (a seed só cria os três usuários; **não** cria evento):
   - **`$E1`** — o organizador A **cria e publica** um evento pela própria interface; o `id` (`evt_…`)
     sai no `Location` do `303` da criação.
   - **`$C1`** — um ingresso **confirmado** de `$E1`: compre pela **API de parceiros** com o cartão
     `…0001` (aprova rápido) e leia o `code` de 8 caracteres que o `202` devolve. É esse código que os
     itens X03/X10 usam.
   ```
   # $E1: A cria e publica. O `Location` do 303 traz `?recado=…` no fim: o `sed` abaixo corta a
   # query. Sem esse corte o id fica "evt_XXXX?recado=…" e todo comando seguinte falha (o
   # publicar dá 405, a compra diz que o evento não existe).
   E1=$(curl -s -b /tmp/catraca-f2-orgA.txt -X POST "$WEB/organizador/eventos" \
     --data-urlencode 'nome=Jazz no Porão' --data-urlencode 'inicio=2027-06-01T20:00' \
     --data-urlencode 'local=Bar' --data-urlencode 'lotacao=5' --data-urlencode 'preco=100.00' \
     -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
     | sed 's#.*/organizador/eventos/##; s#[/?].*##')
   echo "E1=$E1"
   curl -s -b /tmp/catraca-f2-orgA.txt -X POST "$WEB/organizador/eventos/$E1/publicar" -o /dev/null
   # $C1: compra pela API (o cartão …0001 confirma em 2–5 s); o `code` do 202 é o C1
   T1=$(curl -s -X POST "$API/api/partner/events/$E1/purchases" -H "X-Api-Key: $KEY" \
     -H 'Content-Type: application/json' \
     -d '{"buyerEmail":"t@example.com","cardNumber":"4000000000000001"}' | jq -r .ticketId)
   C1=$(curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T1" | jq -r .code)
   ```
5. Inspeção do banco:
   ```
   psql_catraca() { docker compose exec -T db psql -U catraca -d catraca -c "$1"; }
   ```

## Itens verificáveis

### F2-C1 — Participante cria conta e passa a ver "Meus ingressos"
- **Comando / efeito observável:**
  ```
  curl -s -c /tmp/catraca-f2-nova.txt -X POST "$WEB/criar-conta" \
    --data-urlencode 'nome=Ana' --data-urlencode 'email=ana+nova@example.com' --data-urlencode 'senha=trocar123' \
    -o /dev/null -w '%{http_code}\n'
  curl -s -b /tmp/catraca-f2-nova.txt "$WEB/meus-ingressos" -o /dev/null -w '%{http_code}\n'
  psql_catraca "select papel from usuarios where email='ana+nova@example.com';"
  ```
- **Esperado:** cadastro → `303` (já logado); `/meus-ingressos` → `200` (página de "Meus ingressos",
  vazia até F4); `papel` = `participante`. (brief)
- **Evidência a arquivar:** os dois códigos HTTP e o papel no banco.

### F2-C2 — E-mail não se repete; senha errada não autentica
- **Comando / efeito observável:**
  ```
  curl -s -X POST "$WEB/criar-conta" \
    --data-urlencode 'nome=Ana2' --data-urlencode 'email=ana+nova@example.com' --data-urlencode 'senha=x1234567' \
    -o /dev/null -w '%{http_code}\n'                          # 400 (e-mail em uso)
  curl -s -X POST "$WEB/entrar" \
    --data-urlencode 'email=ana+nova@example.com' --data-urlencode 'senha=errada' \
    -o /dev/null -w '%{http_code}\n'                          # 200 (re-render, sem sessão)
  psql_catraca "select count(*) from usuarios where email='ana+nova@example.com';"   # 1
  ```
- **Esperado:** e-mail repetido → `400` e contagem continua `1`; senha errada → o formulário
  re-renderiza (`200`) com a mensagem genérica, **sem** cookie de sessão (não autentica). (brief)
- **Evidência a arquivar:** os dois códigos HTTP e a contagem.

### F2-C3 — Organizador da seed só vê os próprios eventos, inclusive pela URL direta
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f2-orgA.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'   # 200 (E1 é de A)
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'   # 404 (E1 não é de B)
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" | grep -c 'Jazz no Porão'          # 0
  ```
- **Esperado:** dono → `200`; outro organizador → `404` e o nome do evento **não** aparece no corpo
  (`0`). (R13)
- **Evidência a arquivar:** os três códigos/count.

### F2-C4 — Participante e visitante não acessam a área de organizador
- **Comando / efeito observável:**
  ```
  curl -s "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code} %{redirect_url}\n'   # visitante: 303 /entrar
  curl -s -b /tmp/catraca-f2-part.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'  # participante: 403
  curl -s -b /tmp/catraca-f2-part.txt "$WEB/organizador/eventos/$E1" | grep -c 'Jazz no Porão'         # 0
  ```
- **Esperado:** visitante → `303` para `/entrar`; participante → `403` sem nenhum dado do evento
  (`0`). (R13)
- **Evidência a arquivar:** os três códigos/count.

### F2-C5 — Não existe cadastro de organizador
- **Comando / efeito observável:**
  ```
  curl -s -o /dev/null -w '%{http_code}\n' "$WEB/cadastro-organizador"          # 404
  curl -s -X POST "$WEB/criar-conta" \
    --data-urlencode 'nome=X' --data-urlencode 'email=x+org@example.com' \
    --data-urlencode 'senha=x1234567' --data-urlencode 'papel=organizador' -o /dev/null -w '%{http_code}\n'
  psql_catraca "select papel from usuarios where email='x+org@example.com';"        # participante
  ```
- **Esperado:** a rota de cadastro de organizador não existe (`404`); mesmo mandando `papel=organizador`,
  a conta nasce `participante`. (R13 / fora de escopo)
- **Evidência a arquivar:** os códigos HTTP e o papel no banco.

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f2-orgA.txt "$WEB/organizador/eventos/$E1" | grep -c 'name="nome"'   # ≥1 (formulário)
  curl -s "$WEB/organizador/eventos/$E1" | grep -c 'name="nome"'                    # 0 (deslogado)
  ```
- **Esperado:** logado como dono → o formulário aparece; deslogado → sem formulário e sem o nome do
  evento. Depende de F1 na `main` (a página de gestão). (R13, R04)
- **Evidência a arquivar:** as duas contagens.

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" do comprador)
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depois do merge de F4)
  ```
  # participante ana compra E1 (vitrine), depois:
  curl -s -b /tmp/catraca-f2-nova.txt "$WEB/meus-ingressos" | grep -c 'Jazz no Porão'     # ≥1 (é a compradora)
  curl -s -b /tmp/catraca-f2-part.txt "$WEB/meus-ingressos" | grep -c 'Jazz no Porão'     # 0 (outro participante)
  ```
- **Esperado:** o ingresso aparece na lista de quem comprou e **não** na de outro participante. Depende
  de F4 (onda 2). (R09)
- **Evidência a arquivar:** as duas contagens.

### X10 — E10 F2→F6 (organizador B não faz check-in no evento de A)
- **Comando / efeito observável:** (verificável a partir da **onda 3**, depois do merge de F6)
  ```
  curl -s -b /tmp/catraca-f2-orgB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" \
    --data-urlencode 'codigo='$C1 -o /dev/null -w '%{http_code}\n'
  psql_catraca "select check_in_em from ingressos where codigo='$C1';"          # continua NULL
  ```
- **Esperado:** B recebe `404`/`403` e o check-in de E1 **não** é gravado (`check_in_em` NULL).
  Depende de F6 (onda 3). (R13, R10)
- **Evidência a arquivar:** código HTTP e o valor de `check_in_em`.

### X14 — E14 F2→F7 (organizador B não cancela o evento de A)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  curl -s -b /tmp/catraca-f2-orgB.txt -X POST "$WEB/organizador/eventos/$E1/cancelar" -o /dev/null -w '%{http_code}\n'
  psql_catraca "select status from eventos where id='$E1';"                      # continua published
  ```
- **Esperado:** B recebe `404`/`403`; E1 segue `published`. Depende de F7 (onda 4). (R13, R11)
- **Evidência a arquivar:** código HTTP e o status no banco.

### X18 — E18 F2→F8 (organizador B não vê o painel de A)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F8)
  ```
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'   # 404
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" | grep -Eic 'confirmados|receita'  # 0
  ```
- **Esperado:** B não obtém nenhum número do painel de E1, nem pela lista nem pela URL direta.
  Depende de F8 (onda 4) para o conteúdo do painel e de F1 para a página. (R13, R12)
- **Evidência a arquivar:** código HTTP e a contagem.

### X20 — E20 F1→F2 (a guarda recorta o evento pelo carregamento de F1)
- **Comando / efeito observável:**
  ```
  # B logado no evento de A, e o mesmo pedido para um evento que não existe
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'   # 404
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" | grep -c 'Jazz no Porão'          # 0
  curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/evt_nao_existe" -o /dev/null -w '%{http_code}\n'   # 404
  ```
- **Esperado:** os dois pedidos de B respondem **`404`**, iguais entre si, e o corpo não traz o nome do
  evento. É o `404` — em vez de `403` — que mostra que a guarda pergunta o evento a F1
  (`carregar_evento`) e trata "não é meu" como "não existe", sem revelar que o recurso existe. Depende de
  F1 (onda 1). (R13, R04)
- **Evidência a arquivar:** os dois códigos HTTP e as contagens do corpo.

## Mapa critério → item

| Critério (PRD) | Item(ns) do contrato |
|---|---|
| F2-C1 | F2-C1 |
| F2-C2 | F2-C2 |
| F2-C3 | F2-C3 |
| F2-C4 | F2-C4 |
| F2-C5 | F2-C5 |
| X01 (E01 F2→F1) | X01 |
| X03 (E03 F2→F4) | X03 |
| X10 (E10 F2→F6) | X10 |
| X14 (E14 F2→F7) | X14 |
| X18 (E18 F2→F8) | X18 |
| X20 (E20 F1→F2) | X20 |

## Itens não verificáveis com comando

- **"O cadastro de organizador não existe"** (F2-C5) prova-se por varredura de rotas (o `404` acima) e
  inspeção do arquivo de rotas; não há uma flag que diga "não existe".
- **"A senha está hasheada"** só se verifica por inspeção do banco (`senha_hash` não contém a senha em
  claro) — não é um critério do PRD, mas sustenta F2-C2.
- **"A sessão persiste entre recarregamentos"** observa-se reusando o cookie jar em chamadas seguidas; a
  validade de 7 dias não tem comando próprio.
