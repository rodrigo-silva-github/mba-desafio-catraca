# Contrato — F6 Check-in

**Onda:** 3
**Provê:** o check-in por código na página de gestão com a lista ordenada de mensagens de R10 e o
registro de `checkedIn` usado pelo painel.
**Consome:** F1 (página de gestão, R04), F4 (código, status e `checkedIn` do ingresso) e F2 (guarda
de organizador e recorte do evento próprio).
**Relações cobertas:** E08 (F1→F6, critério X08), E09 (F4→F6, critério X09), E10 (F2→F6, critério X10).

## Pré-requisitos de ambiente

- Subida: `./scripts/up.sh`. Derrubar: `./scripts/down.sh`. Gates: `./scripts/gates.sh`.
- Endereços: `$WEB=http://localhost:8000`. A página de gestão é a URL própria do evento (R04), sob
  `$WEB/organizador/eventos/{id}`.
- Contas da seed: organizador A, organizador B e (para X) participante. Credenciais no README.
- Estado de partida: evento **E1** publicado com um ingresso **`confirmed`** (cartão `…0001`) cujo
  código é **C1**, e um ingresso **`pending`** (cartão `…0004`) cujo código é **C2**. Um evento
  cancelado **E3** com um `confirmed` cujo código é **C6**. Para os comandos com sessão, autenticar
  como A guardando o cookie em `/tmp/catraca-f6-cookA.txt` (e B em `/tmp/catraca-f6-cookB.txt`).
- Os arquivos de cookie (`/tmp/catraca-f6-*.txt`) são **privados desta feature de propósito**: assim a
  avaliação de F6 não colide com a de outra feature — nem com outra execução de F6 — na mesma máquina.

## Itens verificáveis

### F6-C1 — As cinco mensagens exatas, na ordem de R10
- **Comando / efeito observável:** na página de gestão de E1 (logado como A), submeter o formulário de
  check-in, um por vez, com: um código inexistente (`ZZZZZZZZ`); um `pending` (C2); repetir C1 depois
  de já usado. Em E3 (cancelado), abrir a página.
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=ZZZZZZZZ' | grep -o 'Ingresso inválido para este evento'
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C2'       | grep -o 'Ingresso não confirmado'
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1'       | grep -o 'Entrada liberada'
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1'       | grep -o 'Ingresso já utilizado'
  curl -s -b /tmp/catraca-f6-cookA.txt "$WEB/organizador/eventos/$E3" | grep -o 'Evento cancelado'
  ```
- **Esperado:** exatamente, na ordem pedida: `Ingresso inválido para este evento`, `Ingresso não
  confirmado`, `Entrada liberada`, `Ingresso já utilizado` (na repetição) e `Evento cancelado` na
  página de E3 (no lugar do campo de check-in, ou como resposta ao submeter).
- **Evidência a arquivar:** as cinco saídas (ou screenshots das cinco situações).

### F6-C2 — Check-in de um `confirmed` grava `checkedIn` e o painel conta Check-ins 1
- **Comando / efeito observável:** submeter C1 (confirmed); consultar o ingresso pela API e o painel.
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1'
  curl -s -H "X-Api-Key: $KEY" "$API/api/partner/tickets/$T1" | jq '.checkedIn'   # true
  docker compose exec -T db psql -U catraca -d catraca -c "select check_in_em from ingressos where codigo='C1';"
  ```
- **Esperado:** `checkedIn` vira `true`; `check_in_em` deixa de ser NULL; `status` continua
  `confirmed`; o painel de E1 passa a mostrar **Check-ins 1** (e Confirmados inalterado).
- **Evidência a arquivar:** o `checkedIn` retornado, a linha do banco e o número de Check-ins do painel.

### F6-C3 — O mesmo código não libera duas vezes
- **Comando / efeito observável:** submeter C1 duas vezes seguidas.
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1' | grep -o 'Entrada liberada'
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1' | grep -o 'Ingresso já utilizado'
  ```
- **Esperado:** a primeira resposta é `Entrada liberada`; a segunda é `Ingresso já utilizado`; o
  painel **continua** mostrando Check-ins 1 (o timestamp não é reescrito).
- **Evidência a arquivar:** as duas mensagens e o número de Check-ins após a segunda.

### F6-C4 — `pending` responde "Ingresso não confirmado" e não é marcado
- **Comando / efeito observável:** submeter C2 (pending).
  ```
  curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C2' | grep -o 'Ingresso não confirmado'
  docker compose exec -T db psql -U catraca -d catraca -c "select status, check_in_em from ingressos where codigo='C2';"
  ```
- **Esperado:** mensagem `Ingresso não confirmado`; no banco, `check_in_em` continua NULL e o
  `status` continua `pending` (não é marcado como utilizado).
- **Evidência a arquivar:** a mensagem e a linha do banco.

### X08 — Formulário de check-in na página de gestão; cancelado mostra "Evento cancelado"
> Cross-feature da aresta E08 (F1→F6). **Pressupõe F1 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:** abrir a página de gestão (URL própria de R04) de um evento publicado
  e de um cancelado.
- **Esperado:** o evento publicado tem o **campo de check-in**; o cancelado mostra `Evento cancelado`
  no lugar do campo.
- **Evidência a arquivar:** os dois trechos de HTML (ou screenshots).

### X09 — O código de "Meus ingressos" é o aceito; não cruza eventos
> Cross-feature da aresta E09 (F4→F6). **Pressupõe F4 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:** usar o código exibido em "Meus ingressos" (comprando E1 na vitrine)
  no check-in de E1 (aceita); usar o código de um ingresso de **outro** evento (E2) no check-in de E1.
- **Esperado:** o código de E1 → `Entrada liberada` (quando confirmed); o código de E2 → `Ingresso
  inválido para este evento` (E1). O mesmo código comprado na vitrine e o comprado pela API valem.
- **Evidência a arquivar:** as duas mensagens.

### X10 — O organizador B não faz check-in no evento de A
> Cross-feature da aresta E10 (F2→F6). **Pressupõe F2 na `main`.** Verificável na onda 3.
- **Comando / efeito observável:**
  ```
  curl -s -b /tmp/catraca-f6-cookB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1' -w '\n%{http_code}\n'
  ```
- **Esperado:** recusa (o formulário não é servido / a mensagem de sucesso `Entrada liberada` **não**
  aparece); nenhum dado de E1 vaza no corpo além do que R13 permite. O `checkedIn` de C1 não muda.
- **Evidência a arquivar:** o status/HTML da tentativa de B e a confirmação de que C1 não foi marcado.

## Mapa critério → item

| Critério (PRD) | Item do contrato |
|---|---|
| F6-C1 | F6-C1 — As cinco mensagens na ordem |
| F6-C2 | F6-C2 — Grava `checkedIn`, painel Check-ins 1 |
| F6-C3 | F6-C3 — Não libera duas vezes |
| F6-C4 | F6-C4 — `pending` não confirmado e não marcado |
| X08 (E08) | X08 — Campo de check-in / Evento cancelado |
| X09 (E09) | X09 — Código de "Meus ingressos" e não cruzamento |
| X10 (E10) | X10 — B não faz check-in no evento de A |

## Itens não verificáveis com comando

- **A redação exata da mensagem "na tela"** depende do template; o contrato verifica por `grep` sobre o
  HTML. Se a página usar acentuação/HTML escapado, a verificação passa a ser por inspeção visual.
- **R10 admite "Evento cancelado no lugar do campo OU na lista"** — este contrato assume a primeira
  forma (campo escondido). Se a implementação escolher a segunda, o item X08 e a última linha de F6-C1
  passam a ser pela lista ao submeter.
