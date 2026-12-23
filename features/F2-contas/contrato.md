# Contrato — F2 Contas, sessão e escopo

- **Onda:** 1
- **Provê:** cadastro de participante, login, logout, sessão persistida (`contas.servico`:
  `criar_conta_participante`, `autenticar`, `usuario_atual`, `iniciar_sessao`, `encerrar_sessao`) e as
  guardas `exigir_participante` / `exigir_organizador` / `exigir_evento_do_organizador`
  (`contas.guardas`) — o recorte por organizador de R13 reutilizável.
- **Consome:** nada (base de identidade). Lê `eventos.servico.carregar_evento` (F1) dentro de
  `exigir_evento_do_organizador`.
- **Relações cobertas:** E01, E03, E10, E14, E18 (itens X01, X03, X10, X14, X18 abaixo).

## Pré-requisitos de ambiente

1. Subir tudo com a seed:
   ```
   ./scripts/up.sh
   ```
2. Endereços e credenciais (do README):
   ```
   WEB=http://localhost:8000
   API=http://localhost:8000
   ORG_A_EMAIL=<organizador A do README>; ORG_A_SENHA=<senha A do README>
   ORG_B_EMAIL=<organizador B do README>; ORG_B_SENHA=<senha B do README>
   PART_EMAIL=<participante do README>;   PART_SENHA=<senha do participante do README>
   ```
3. Sessões em cookie jars (usadas nos itens):
   ```
   curl -s -c /tmp/orgA.txt -b /tmp/orgA.txt -X POST "$WEB/sessao" \
     --data-urlencode "email=$ORG_A_EMAIL" --data-urlencode "senha=$ORG_A_SENHA" -o /dev/null
   curl -s -c /tmp/orgB.txt -b /tmp/orgB.txt -X POST "$WEB/sessao" \
     --data-urlencode "email=$ORG_B_EMAIL" --data-urlencode "senha=$ORG_B_SENHA" -o /dev/null
   curl -s -c /tmp/part.txt -b /tmp/part.txt -X POST "$WEB/sessao" \
     --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null
   ```
4. Inspeção do banco:
   ```
   psql_catraca() { docker compose exec -T db psql -U catraca -d catraca -c "$1"; }
   ```

## Itens verificáveis

### F2-C1 — Participante cria conta e passa a ver "Meus ingressos"
- **Comando / efeito observável:**
  ```
  curl -s -c /tmp/nova.txt -X POST "$WEB/contas" \
    --data-urlencode 'nome=Ana' --data-urlencode 'email=ana+nova@example.com' --data-urlencode 'senha=trocar123' \
    -o /dev/null -w '%{http_code}\n'
  curl -s -b /tmp/nova.txt "$WEB/meus-ingressos" -o /dev/null -w '%{http_code}\n'
  psql_catraca "select papel from users where email='ana+nova@example.com';"
  ```
- **Esperado:** cadastro → `302` (já logado); `/meus-ingressos` → `200` (página de "Meus ingressos",
  vazia até F4); `papel` = `participante`. (brief)
- **Evidência a arquivar:** os dois códigos HTTP e o papel no banco.

### F2-C2 — E-mail não se repete; senha errada não autentica
- **Comando / efeito observável:**
  ```
  curl -s -X POST "$WEB/contas" \
    --data-urlencode 'nome=Ana2' --data-urlencode 'email=ana+nova@example.com' --data-urlencode 'senha=x1234567' \
    -o /dev/null -w '%{http_code}\n'                          # 400 (e-mail em uso)
  curl -s -X POST "$WEB/sessao" \
    --data-urlencode 'email=ana+nova@example.com' --data-urlencode 'senha=errada' \
    -o /dev/null -w '%{http_code}\n'                          # 400
  psql_catraca "select count(*) from users where email='ana+nova@example.com';"   # 1
  ```
- **Esperado:** e-mail repetido → `400` e contagem continua `1`; senha errada → `400` (não autentica,
  sem cookie de sessão válido). (brief)
- **Evidência a arquivar:** os dois códigos HTTP e a contagem.

### F2-C3 — Organizador da seed só vê os próprios eventos, inclusive pela URL direta
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/orgA.txt "$WEB/eventos/$E1/gestao" -o /dev/null -w '%{http_code}\n'   # 200 (E1 é de A)
  curl -s -b /tmp/orgB.txt "$WEB/eventos/$E1/gestao" -o /dev/null -w '%{http_code}\n'   # 404 (E1 não é de B)
  curl -s -b /tmp/orgB.txt "$WEB/eventos/$E1/gestao" | grep -c 'Jazz no Porão'          # 0
  ```
- **Esperado:** dono → `200`; outro organizador → `404` e o nome do evento **não** aparece no corpo
  (`0`). (R13)
- **Evidência a arquivar:** os três códigos/count.

### F2-C4 — Participante e visitante não acessam a área de organizador
- **Comando / efeito observável:**
  ```
  curl -s "$WEB/eventos/$E1/gestao" -o /dev/null -w '%{http_code} %{redirect_url}\n'   # visitante: 302 /entrar
  curl -s -b /tmp/part.txt "$WEB/eventos/$E1/gestao" -o /dev/null -w '%{http_code}\n'  # participante: 403
  curl -s -b /tmp/part.txt "$WEB/eventos/$E1/gestao" | grep -c 'Jazz no Porão'         # 0
  ```
- **Esperado:** visitante → `302` para `/entrar`; participante → `403` sem nenhum dado do evento
  (`0`). (R13)
- **Evidência a arquivar:** os três códigos/count.

### F2-C5 — Não existe cadastro de organizador
- **Comando / efeito observável:**
  ```
  curl -s -o /dev/null -w '%{http_code}\n' "$WEB/cadastro-organizador"          # 404
  curl -s -X POST "$WEB/contas" \
    --data-urlencode 'nome=X' --data-urlencode 'email=x+org@example.com' \
    --data-urlencode 'senha=x1234567' --data-urlencode 'papel=organizador' -o /dev/null -w '%{http_code}\n'
  psql_catraca "select papel from users where email='x+org@example.com';"        # participante
  ```
- **Esperado:** a rota de cadastro de organizador não existe (`404`); mesmo mandando `papel=organizador`,
  a conta nasce `participante`. (R13 / fora de escopo)
- **Evidência a arquivar:** os códigos HTTP e o papel no banco.

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/orgA.txt "$WEB/eventos/$E1/gestao" | grep -c 'name="nome"'   # ≥1 (formulário)
  curl -s "$WEB/eventos/$E1/gestao" | grep -c 'name="nome"'                    # 0 (deslogado)
  ```
- **Esperado:** logado como dono → o formulário aparece; deslogado → sem formulário e sem o nome do
  evento. Depende de F1 na `main` (a página de gestão). (R13, R04)
- **Evidência a arquivar:** as duas contagens.

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" do comprador)
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depois do merge de F4)
  ```
  # participante ana compra E1 (vitrine), depois:
  curl -s -b /tmp/nova.txt "$WEB/meus-ingressos" | grep -c 'Jazz no Porão'     # ≥1 (é a compradora)
  curl -s -b /tmp/part.txt "$WEB/meus-ingressos" | grep -c 'Jazz no Porão'     # 0 (outro participante)
  ```
- **Esperado:** o ingresso aparece na lista de quem comprou e **não** na de outro participante. Depende
  de F4 (onda 2). (R09)
- **Evidência a arquivar:** as duas contagens.

### X10 — E10 F2→F6 (organizador B não faz check-in no evento de A)
- **Comando / efeito observável:** (verificável a partir da **onda 3**, depois do merge de F6)
  ```
  curl -s -b /tmp/orgB.txt -X POST "$WEB/eventos/$E1/check-in" \
    --data-urlencode 'codigo='$C1 -o /dev/null -w '%{http_code}\n'
  psql_catraca "select checked_in_at from tickets where code='$C1';"            # continua NULL
  ```
- **Esperado:** B recebe `404`/`403` e o check-in de E1 **não** é gravado (`checked_in_at` NULL).
  Depende de F6 (onda 3). (R13, R10)
- **Evidência a arquivar:** código HTTP e o valor de `checked_in_at`.

### X14 — E14 F2→F7 (organizador B não cancela o evento de A)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  curl -s -b /tmp/orgB.txt -X POST "$WEB/eventos/$E1/cancelar" -o /dev/null -w '%{http_code}\n'
  psql_catraca "select status from events where id='$E1';"                      # continua published
  ```
- **Esperado:** B recebe `404`/`403`; E1 segue `published`. Depende de F7 (onda 4). (R13, R11)
- **Evidência a arquivar:** código HTTP e o status no banco.

### X18 — E18 F2→F8 (organizador B não vê o painel de A)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F8)
  ```
  curl -s -b /tmp/orgB.txt "$WEB/eventos/$E1/gestao" -o /dev/null -w '%{http_code}\n'   # 404
  curl -s -b /tmp/orgB.txt "$WEB/eventos/$E1/gestao" | grep -Eic 'confirmados|receita'  # 0
  ```
- **Esperado:** B não obtém nenhum número do painel de E1, nem pela lista nem pela URL direta.
  Depende de F8 (onda 4) para o conteúdo do painel e de F1 para a página. (R13, R12)
- **Evidência a arquivar:** código HTTP e a contagem.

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

## Itens não verificáveis com comando

- **"O cadastro de organizador não existe"** (F2-C5) prova-se por varredura de rotas (o `404` acima) e
  inspeção do arquivo de rotas; não há uma flag que diga "não existe".
- **"A senha está hasheada"** só se verifica por inspeção do banco (`senha_hash` não contém a senha em
  claro) — não é um critério do PRD, mas sustenta F2-C2.
- **"A sessão persiste entre recarregamentos"** observa-se reusando o cookie jar em chamadas seguidas; a
  validade de 7 dias não tem comando próprio.
