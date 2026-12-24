# Contrato — F1 Eventos

- **Onda:** 1
- **Provê:** recurso Evento (`eventos.servico`: `criar_evento`, `editar_evento`, `publicar_evento`,
  `listar_eventos_do_organizador`, `listar_eventos_publicos`, `carregar_evento`), a listagem pública da
  vitrine/API e a página de gestão de URL própria.
- **Consome:** identidade e sessão do organizador de **F2** (`exigir_organizador`,
  `exigir_evento_do_organizador`, `usuario_atual`); disponibilidade de vagas de **F4**
  (`vagas_ocupadas`), usada no ramo de R03 de `editar_evento`.
- **Relações cobertas:** E01, E02, E06, E08, E11, E15, E19, E20 (itens X01, X02, X06, X08, X11,
  X15, X19, X20 abaixo).

## Pré-requisitos de ambiente

1. Subir tudo a partir de um clone limpo, com a seed carregada, sem outro passo:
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
3. Sessão do organizador A num cookie jar (usada em vários itens):
   ```
   curl -s -c /tmp/catraca-f1-orgA.txt -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/entrar" \
     --data-urlencode "email=$ORG_A_EMAIL" --data-urlencode "senha=$ORG_A_SENHA" \
     -o /dev/null -w '%{http_code}\n'          # 303
   ```
   Os arquivos de cookie (`/tmp/catraca-f1-*.txt`) são **privados desta feature de propósito**:
   assim a avaliação de F1 não colide com a de outra feature — nem com outra execução de F1 —
   rodando ao mesmo tempo na mesma máquina.
4. Acesso ao banco para inspeção:
   ```
   psql_catraca() { docker compose exec -T db psql -U catraca -d catraca -c "$1"; }
   ```
5. Rodar os gates (fecham a feature):
   ```
   ./scripts/gates.sh
   ```

## Estado de partida

A **seed cria só os usuários** — nenhum evento. Quase todos os itens usam o `$E1`, e ele **é criado
pelo próprio F1-C1** (rascunho, "Jazz no Porão", lotação 2, R$ 100,00) e **publicado pelo F1-C4**.
Por isso os itens são executados **na ordem do documento**: o C1 cria, o C2 tenta editar, o C3 testa
o que é recusado, o C4 publica — e daí em diante o `$E1` é o evento publicado que os outros itens
usam.

**Não crie o `$E1` à mão antes do C1.** Um segundo evento com o mesmo nome faria as contagens do
próprio C1 (o `grep` da vitrine e o `jq` da API, que esperam `0`) contarem dois, e o C4 receberia
`400` em vez de `303` — porque já estaria publicado.

Só **dois** ids não saem de nenhum item e precisam ser criados aqui:

```bash
# $DRAFT: o rascunho que o X06 publica para vê-lo aparecer na API
DRAFT=$(curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
      --data-urlencode 'nome=Ensaio em Rascunho' --data-urlencode 'inicio=2027-02-10T20:00' \
      --data-urlencode 'local=Porão' --data-urlencode 'lotacao=5' --data-urlencode 'preco=50.00' \
      -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
      | sed 's#.*/organizador/eventos/##; s#[/?].*##')

# $DRAFT_CANCEL: o rascunho que o X11 usa para provar que rascunho não se cancela
DRAFT_CANCEL=$(curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
      --data-urlencode 'nome=Blues em Rascunho' --data-urlencode 'inicio=2027-03-05T20:00' \
      --data-urlencode 'local=Porão' --data-urlencode 'lotacao=5' --data-urlencode 'preco=50.00' \
      -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
      | sed 's#.*/organizador/eventos/##; s#[/?].*##')

echo "DRAFT=$DRAFT DRAFT_CANCEL=$DRAFT_CANCEL"
```

**Dois rascunhos, não um.** O **X06 publica** o `$DRAFT` — é o que ele demonstra na API — e o **X11
precisa de um evento que continue em `draft`** para tentar cancelá-lo. Com o mesmo id, o X06 publica
justamente o que o X11 quer ver em `draft`: os dois se contradizem. Por isso são dois.

O `Location` da criação traz `?recado=…` no fim — é o `sed` acima que corta a query. Sem o corte o id
fica `evt_XXXX?recado=…` e **todo comando seguinte falha** (o publicar dá `405`, o evento "não
existe"). Vale para todo item que crie um evento e use o id depois, inclusive os que criam o seu
próprio (`$EC`, no X08).

## Itens verificáveis

### F1-C1 — Criar evento grava `draft` e não aparece na vitrine nem na API
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
    --data-urlencode 'nome=Jazz no Porão' --data-urlencode 'inicio=2027-01-15T21:00' \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=100.00' \
    -o /dev/null -w '%{http_code}\n'
  psql_catraca "select status,lotacao,preco_centavos from eventos where nome='Jazz no Porão';"
  curl -s "$WEB/" | grep -c 'Jazz no Porão'
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq 'map(select(.name=="Jazz no Porão"))|length'
  ```
- **Esperado:** POST → `303`; a linha tem `status=draft`, `lotacao=2`, `preco_centavos=10000`; a vitrine
  devolve `0` ocorrências; a API devolve `0` eventos com esse nome. (R01, R02)
- **Evidência a arquivar:** saída dos quatro comandos (código HTTP, linha do banco, contagens).

### F1-C2 — Data de início no passado é rejeitada, na criação e na edição
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
    --data-urlencode 'nome=Passado' --data-urlencode 'inicio=2020-01-01T20:00' \
    --data-urlencode 'local=Bar' --data-urlencode 'lotacao=1' --data-urlencode 'preco=10.00' \
    -o /dev/null -w '%{http_code}\n'
  psql_catraca "select count(*) from eventos where nome='Passado';"
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$E1/editar" \
    --data-urlencode 'nome=Jazz no Porão' --data-urlencode 'inicio=2020-01-01T20:00' \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=100.00' \
    -o /dev/null -w '%{http_code}\n'
  psql_catraca "select inicio from eventos where id='$E1';"
  ```
- **Esperado:** criação → `400` (nada gravado: contagem `0`); edição → `400` e `inicio` de E1
  inalterado. (R01)
- **Evidência a arquivar:** códigos HTTP e as duas consultas.

### F1-C3 — Lotação 0 ou preço 0 é rejeitado
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
    --data-urlencode 'nome=SemVaga' --data-urlencode 'inicio=2027-02-01T20:00' \
    --data-urlencode 'local=Bar' --data-urlencode 'lotacao=0' --data-urlencode 'preco=10.00' -o /dev/null -w '%{http_code}\n'
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
    --data-urlencode 'nome=DeGraca' --data-urlencode 'inicio=2027-02-01T20:00' \
    --data-urlencode 'local=Bar' --data-urlencode 'lotacao=5' --data-urlencode 'preco=0' -o /dev/null -w '%{http_code}\n'
  psql_catraca "select count(*) from eventos where nome in ('SemVaga','DeGraca');"
  ```
- **Esperado:** ambos `400`; contagem `0`. (R01)
- **Evidência a arquivar:** dois códigos HTTP e a contagem.

### F1-C4 — Publicar torna `published` e o evento passa a aparecer na vitrine e na API
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$E1/publicar" -o /dev/null -w '%{http_code}\n'
  psql_catraca "select status from eventos where id='$E1';"
  curl -s "$WEB/" | grep -c 'Jazz no Porão'
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq '.[]|select(.name=="Jazz no Porão")|.id'
  ```
- **Esperado:** `303`; `status=published`; vitrine ≥ `1`; a API devolve o id do evento. (R02)
- **Evidência a arquivar:** código HTTP, status no banco e as duas saídas.

### F1-C5 — Reduzir a lotação abaixo das vagas ocupadas é rejeitado; aumentar é aceito
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depois do merge de F4 — precisa
  de uma compra pendente/confirmada ocupando vaga)
  ```
  # com E1 published, faça 2 compras (vitrine ou API) para ocupar 2 vagas
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$E1/editar" \
    --data-urlencode 'nome=Jazz no Porão' --data-urlencode 'inicio=2027-01-15T21:00' \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=1' --data-urlencode 'preco=100.00' -o /dev/null -w '%{http_code}\n'
  psql_catraca "select lotacao from eventos where id='$E1';"       # continua 2
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$E1/editar" \
    --data-urlencode 'nome=Jazz no Porão' --data-urlencode 'inicio=2027-01-15T21:00' \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=3' --data-urlencode 'preco=100.00' -o /dev/null -w '%{http_code}\n'
  psql_catraca "select lotacao from eventos where id='$E1';"       # 3
  ```
- **Esperado:** reduzir para 1 → `400` e `lotacao` segue `2`; aumentar para 3 → `303` e `lotacao` vira
  `3`. (R03)
- **Corrida (o encontro com F4):** a regra vale também com uma compra em andamento, e o comando acima
  não a exercita — ele é sequencial. `tests/test_concorrencia_edicao_e_cancelamento.py` força a compra
  a commitar no meio da edição e exige `vagas ocupadas <= lotação`: com a trava da linha do evento, a
  edição espera a compra e **recusa** a lotação 3 (são 4 ocupadas).
- **Evidência a arquivar:** códigos HTTP, as consultas de `lotacao` e o teste da corrida em verde.

### F1-C6 — Mudar o preço não altera compras anteriores; novas compras usam o preço novo
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depende de F4 gravar
  `preco_centavos` por compra)
  ```
  psql_catraca "select preco_centavos from ingressos where evento_id='$E1' order by criado_em;"   # 10000 nas antigas
  # edite E1 para preco=150.00  e faça uma nova compra; então:
  psql_catraca "select preco_centavos from ingressos where evento_id='$E1' order by criado_em;"   # última = 15000
  ```
- **Esperado:** ingressos comprados antes da mudança seguem `10000`; o comprado depois grava `15000`.
  (R03)
- **Evidência a arquivar:** as duas listagens de `preco_centavos`.

### F1-C7 — Cada evento tem URL própria de gestão, que hospeda todas as ações
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'
  # E1 está PUBLISHED: a página hospeda editar/cancelar/check-in/painel.
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$E1" \
    | grep -Eo '/organizador/eventos/[^"]*/(editar|cancelar|check-in|publicar)'
  # O bloco "publicar" só existe em rascunho — e é a MESMA URL própria que o hospeda.
  # Criar sem publicar (o `Location` da criação é o endereço de gestão do evento criado):
  DR=$(curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
        --data-urlencode 'nome=Blues em Rascunho' --data-urlencode 'inicio=2027-02-20T21:00' \
        --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=100.00' \
        -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
        | sed 's#.*/organizador/eventos/##; s#[/?].*##')
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$DR" \
    | grep -Eo '/organizador/eventos/[^"]*/(editar|cancelar|check-in|publicar)'
  ```
- **Esperado:** `200`; o HTML traz os blocos de edição, cancelamento e check-in (e, com F8 na
  `main`, o painel) — é a **mesma** página de gestão do evento. E no `draft` a **mesma** URL traz o
  bloco `publicar`: publicar é uma ação do evento, servida pela URL própria dele — não uma tela à
  parte. (R04)
- **Evidência a arquivar:** os dois códigos HTTP e os dois trechos de HTML — os blocos presentes no
  estado publicado e o `publicar` presente no rascunho.

### X01 — E01 F2→F1 (sessão do organizador na página de gestão)
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$E1" | grep -c 'name="nome"'      # logado: ≥1 (form)
  curl -s "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'             # deslogado
  curl -s "$WEB/organizador/eventos/$E1" | grep -c 'Jazz no Porão'                    # deslogado: 0
  ```
- **Esperado:** logado → o formulário de edição aparece; deslogado → resposta `303` (redireciona ao
  login) ou `401`/`403`, e o nome do evento **não** aparece no corpo (`0`). Depende de F2 na `main`
  (sessão + `exigir_organizador`). (R13, R04)
- **Evidência a arquivar:** as três saídas.

### X02 — E02 F1→F4 (publicar torna o evento comprável com preço/lotação cadastrados)
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depois do merge de F4)
  ```
  curl -s "$WEB/" | grep -c 'Jazz no Porão'                                       # ≥1 (publicado)
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq '.[]|select(.id=="'$E1'")|{priceCents,availableSeats}'
  # primeira compra de E1 (vitrine logado como participante OU API), então:
  psql_catraca "select preco_centavos from ingressos where evento_id='$E1' order by criado_em limit 1;"
  ```
- **Esperado:** o evento publicado aparece na vitrine/API com `priceCents` e `availableSeats` iguais ao
  cadastro (R02/R05); a primeira compra grava exatamente o `preco_centavos` do evento. Depende de F4 (onda 2).
  (R02, R03, R06)
- **Evidência a arquivar:** saída do `jq` e o `preco_centavos` da primeira compra.

### X06 — E06 F1→F5 (rascunho fora da API; publicado aparece com `availableSeats`)
- **Comando / efeito observável:** (verificável a partir da **onda 3**, depois do merge de F5)
  ```
  # evento em draft:
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq 'map(select(.id=="'$DRAFT'"))|length'   # 0
  # após publicar:
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq '.[]|select(.id=="'$DRAFT'")|.availableSeats'
  ```
- **Esperado:** draft → `0` ocorrências; após publicar → aparece com `availableSeats` = `vagas_disponiveis`
  de R05. Depende de F5 (onda 3). (R02, R05)
- **Evidência a arquivar:** as duas saídas do `jq`.

### X08 — E08 F1→F6 (a página de gestão hospeda o check-in; cancelado mostra "Evento cancelado")
- **Comando / efeito observável:** (verificável a partir da **onda 3** para o check-in; a variante de
  evento cancelado depende de F7, onda 4)
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$E1" | grep -Eio 'codigo|check-?in'
  # em evento cancelado (após F7): este item cria, publica e cancela o seu próprio ($EC),
  # porque o $E1 só é cancelado no X11 — mais adiante.
  EC=$(curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
        --data-urlencode 'nome=Para Cancelar' --data-urlencode 'inicio=2027-04-01T20:00' \
        --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=10.00' \
        -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
        | sed 's#.*/organizador/eventos/##; s#[/?].*##')
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$EC/publicar" -o /dev/null
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$EC/cancelar" -o /dev/null
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$EC" | grep -c 'Evento cancelado'
  ```
- **Esperado:** a página de gestão contém o formulário de check-in (campo de código); em evento
  cancelado aparece `Evento cancelado` no lugar do campo (ou o campo fica e vale a lista de R10).
  Depende de F6 (onda 3) e, para o cancelado, de F7 (onda 4). (R04, R10)
- **Evidência a arquivar:** os trechos de HTML.

### X11 — E11 F1→F7 (só evento publicado pode ser cancelado)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F7)
  ```
  # Rascunho PRÓPRIO deste item ($DRAFT_CANCEL), porque o $DRAFT é o que o X06 publica —
  # ver "Dois rascunhos, não um", no Estado de partida.
  psql_catraca "select status from eventos where id='$DRAFT_CANCEL';"                 # draft
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$DRAFT_CANCEL/cancelar" -o /dev/null -w '%{http_code}\n'
  psql_catraca "select status from eventos where id='$DRAFT_CANCEL';"                 # continua draft
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$E1/cancelar" -o /dev/null -w '%{http_code}\n'  # published: 303
  ```
- **Esperado:** cancelar um `draft` → `400` e status segue `draft`; cancelar um `published` → `303`
  e `status=cancelled`. Depende de F7 (onda 4). (R02, R11)
- **Evidência a arquivar:** códigos HTTP e o status no banco.

### X15 — E15 F1→F8 (o painel aparece na mesma página de gestão)
- **Comando / efeito observável:** (verificável a partir da **onda 4**, depois do merge de F8)
  ```
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$E1" | grep -Ei 'confirmados|pendentes|receita|estornados'
  ```
- **Esperado:** a mesma página de `GET /organizador/eventos/{id}` traz o bloco do painel, para o organizador
  dono. Depende de F8 (onda 4). (R04, R12)
- **Evidência a arquivar:** trecho de HTML da página.

### X19 — E19 F4→F1 (a disponibilidade que F1 usa é a que F4 deriva)
- **Comando / efeito observável:** (verificável a partir da **onda 2**, depois do merge de F4)
  ```
  # Evento PRÓPRIO do item, como o X08 faz com o seu `$EC`: o `$E1` chega ao fim do documento com
  # três compras confirmadas e cancelado pelo X11, e a pré-condição daqui é OUTRA — uma confirmada e
  # uma PENDENTE, porque é a pendente ocupando a vaga que prova a contagem de F4 (R05).
  EX19=$(curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
        --data-urlencode 'nome=E_X19 - Contagem' --data-urlencode 'inicio=2027-05-02T20:00' \
        --data-urlencode 'local=Porão' --data-urlencode 'lotacao=3' --data-urlencode 'preco=100.00' \
        -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
        | sed 's#.*/organizador/eventos/##; s#[/?].*##')
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$EX19/publicar" -o /dev/null
  curl -s -X POST "$API/api/partner/events/$EX19/purchases" -H "X-Api-Key: $KEY" \
    -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x19@example.com","cardNumber":"4000000000000001"}' -o /dev/null   # confirma em 2–5 s
  sleep 6
  curl -s -X POST "$API/api/partner/events/$EX19/purchases" -H "X-Api-Key: $KEY" \
    -H 'Content-Type: application/json' \
    -d '{"buyerEmail":"x19b@example.com","cardNumber":"4000000000000004"}' -o /dev/null  # fica pendente 30–40 s
  # (o resto do item roda dentro dessa janela)
  psql_catraca "select count(*) from ingressos where evento_id='$EX19' and status in ('pending','confirmed');"   # 2
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$EX19/editar" \
    --data-urlencode 'nome=E_X19 - Contagem' --data-urlencode 'inicio=2027-05-02T20:00' \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=1' --data-urlencode 'preco=100.00' -o /dev/null -w '%{http_code}\n'   # 400
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$EX19/editar" \
    --data-urlencode 'nome=E_X19 - Contagem' --data-urlencode 'inicio=2027-05-02T20:00' \
    --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=100.00' -o /dev/null -w '%{http_code}\n'   # 303
  psql_catraca "select lotacao from eventos where id='$EX19';"                     # 2
  ```
- **Esperado:** `400` para a lotação 1 e `303` para a 2, **no evento próprio do item**. O que prova a aresta não é a recusa — F1-C5 já a
  cobre de forma sequencial —, e sim o **número**: são **duas** ocupadas porque a `pending` ocupa (R05), e
  essa derivação é `vagas_ocupadas`, de **F4**. Se F1 contasse por si, a pendente não contaria e a lotação
  1 passaria. Depende de F4 (onda 2). (R03, R05)
- **Evidência a arquivar:** os dois códigos HTTP, a contagem de ocupadas e a lotação final.

### X20 — E20 F1→F2 (a guarda de F2 recorta o evento pelo carregamento de F1)
- **Comando / efeito observável:**
  ```
  # Evento PRÓPRIO do item, publicado: o `$E1` já está cancelado quando o X20 roda (o X11 cancela
  # antes), e a página de um evento cancelado não traz o formulário.
  EX20=$(curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos" \
        --data-urlencode 'nome=E_X20 - Recorte' --data-urlencode 'inicio=2027-05-03T20:00' \
        --data-urlencode 'local=Porão' --data-urlencode 'lotacao=2' --data-urlencode 'preco=100.00' \
        -D - -o /dev/null | grep -i '^location:' | tr -d '\r' \
        | sed 's#.*/organizador/eventos/##; s#[/?].*##')
  curl -s -b /tmp/catraca-f1-orgA.txt -X POST "$WEB/organizador/eventos/$EX20/publicar" -o /dev/null
  # A sessão de B (organizador da seed) — nenhum outro item deste contrato precisa dela, por isso
  # ela nasce aqui:
  curl -s -c /tmp/catraca-f1-orgB.txt -o /dev/null \
    -d 'email=bruno.organizador@catraca.dev&senha=organizador123' "$WEB/entrar"
  # 1) o evento de A, visto por B logado — e por A
  curl -s -b /tmp/catraca-f1-orgB.txt "$WEB/organizador/eventos/$EX20" -o /dev/null -w '%{http_code}\n'   # 404
  curl -s -b /tmp/catraca-f1-orgB.txt "$WEB/organizador/eventos/$EX20" | grep -c 'E_X20'                   # 0
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/$EX20" | grep -c 'name="nome"'             # ≥1
  # 2) um evento que NÃO existe responde igual: é o mesmo caminho de "não achei"
  curl -s -b /tmp/catraca-f1-orgA.txt "$WEB/organizador/eventos/evt_nao_existe" -o /dev/null -w '%{http_code}\n'   # 404
  ```
- **Esperado:** B, **logado**, recebe `404` — e **não** `403`, que denunciaria que o recurso existe —, sem o
  nome do evento no corpo; A recebe o formulário. E o id inexistente responde **igual** ao evento de outro
  organizador: é essa indistinção que mostra o caminho, a guarda de F2 carregando o evento com
  `carregar_evento` de F1 e tratando "não é deste organizador" como "não existe". Depende de F2 (onda 1).
  (R13, R04)
- **Evidência a arquivar:** os quatro códigos/contagens.

## Mapa critério → item

| Critério (PRD) | Item(ns) do contrato |
|---|---|
| F1-C1 | F1-C1 |
| F1-C2 | F1-C2 |
| F1-C3 | F1-C3 |
| F1-C4 | F1-C4 |
| F1-C5 | F1-C5 |
| F1-C6 | F1-C6 |
| F1-C7 | F1-C7 |
| X01 (E01 F2→F1) | X01 |
| X02 (E02 F1→F4) | X02 |
| X06 (E06 F1→F5) | X06 |
| X08 (E08 F1→F6) | X08 |
| X11 (E11 F1→F7) | X11 |
| X15 (E15 F1→F8) | X15 |
| X19 (E19 F4→F1) | X19 |
| X20 (E20 F1→F2) | X20 |

## Itens não verificáveis com comando

- **"A página de gestão é a mesma que hospeda todas as ações"** (F1-C7) só se prova por inspeção: um
  comando confirma que o HTML presente contém os blocos, mas garantir que edição/check-in/painel são o
  **mesmo** documento e não páginas separadas exige ler o CSS/rotas.
- **"O cancelamento é irreversível"** (parte de X11, R11) verifica-se por tentativa de edição/republicação
  (comandos acima), não por uma flag observável direta.
- **Fuso do `datetime-local`** (decisão 4): a conversão só é observável comparando o horário salvo em UTC
  com o exibido; não há critério HTTP direto.
