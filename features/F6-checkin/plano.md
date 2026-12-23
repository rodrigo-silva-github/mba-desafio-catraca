# Plano — F6 Check-in

## Pré-requisitos

- **Onda 1 na `main`:** F1 (página de gestão com URL própria, R04, que hospeda o formulário) e F2
  (`exigir_organizador`, `exigir_evento_do_organizador`, recorte por organizador R13).
- **Onda 2 na `main`:** F4 com o ingresso (`codigo` único, `status`, `check_in_em`) criado por
  `abrir_compra` — o check-in lê exatamente esses campos.
- **Ambiente:** `./scripts/up.sh`; login de organizador da seed; um evento publicado com um ingresso
  `confirmed` (cartão `…0001`) cujo `codigo` é conhecido, e um ingresso `pending` (cartão `…0004`).
- **Modelo:** `ingressos.check_in_em` existe (NULL até o check-in) e `ingressos.codigo` é único.

## Etapas

1. **Implementar a máquina de decisão `registrar_check_in`.**
   - O que fazer: criar a função com a lista ordenada de R10 (inválido → cancelado → não confirmado →
     já utilizado → liberada), aparar espaços do código e fazer o lookup por `(evento_id, codigo)`.
   - Arquivos tocados: `app/catraca/features/checkin/servico.py`.
   - Comando que comprova (unidade):
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f6_checkin.py
     ```

2. **Gravar `check_in_em` só no ramo "Entrada liberada", sem tocar no `status`.**
   - O que fazer: no sucesso, `UPDATE ingressos SET check_in_em = now()` para o `(evento_id, codigo)`;
     nunca alterar `status`. Garantir que o segundo check-in não reescreve.
   - Arquivos tocados: `app/catraca/features/checkin/servico.py`, `app/catraca/features/checkin/rotas.py`.
   - Comando que comprova (banco):
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select codigo, status, check_in_em from ingressos where evento_id='<E1>' and codigo='<C1>';"
     ```

3. **Expor o `POST` de check-in na página de gestão, com escopo.**
   - O que fazer: rota `POST /organizador/eventos/{id}/check-in` protegida por `exigir_organizador` +
     `exigir_evento_do_organizador`; campo de formulário `codigo`; re-renderiza a página com a
     mensagem. Em evento cancelado, exibir `Evento cancelado` no lugar do campo.
   - Arquivos tocados: `app/catraca/features/checkin/rotas.py`, `app/catraca/templates/organizador/_checkin.html`.
   - Comando que comprova (efeito na tela + não vaza para outro organizador):
     ```
     # logado como A, com o cookie de sessão:
     curl -sL -b /tmp/catraca-f6-cookA.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1' | grep -o 'Entrada liberada'
     # como B:
     curl -sL -b /tmp/catraca-f6-cookB.txt -X POST "$WEB/organizador/eventos/$E1/check-in" -d 'codigo=C1' | grep -c 'Entrada liberada'  # 0
     ```

4. **Ligar o registro de check-in ao painel (via F8).**
   - O que fazer: garantir que o painel (F8) conta Check-ins a partir de `check_in_em` em ingressos
     `confirmed` — o check-in só precisa gravar; a contagem é da F8.
   - Arquivos tocados: `app/catraca/features/checkin/servico.py` (contrato de dados).
   - Comando que comprova:
     ```
     curl -s -b /tmp/catraca-f6-cookA.txt "$WEB/organizador/eventos/$E1" | grep -o 'Check-ins[^0-9]*[0-9]*'
     ```

5. **Escrever os testes da lista de mensagens e rodar o gate.**
   - O que fazer: `tests/test_f6_checkin.py` cobrindo as cinco mensagens na ordem, a idempotência e o
     não-marcar de um `pending`; rodar o gate.
   - Arquivos tocados: `tests/test_f6_checkin.py`.
   - Comando que comprova:
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f6_checkin.py && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] `registrar_check_in` devolve as cinco mensagens exatas de R10, na ordem.
- [ ] `Ingresso inválido para este evento` cobre código inexistente **e** código de outro evento.
- [ ] O check-in de um `confirmed` grava `check_in_em` e mantém `status = confirmed`.
- [ ] O segundo check-in do mesmo código devolve `Ingresso já utilizado` e não reescreve o timestamp.
- [ ] Um ingresso `pending` devolve `Ingresso não confirmado` e **não** é marcado.
- [ ] Em evento cancelado, a página mostra `Evento cancelado` no lugar do campo.
- [ ] X08, X09 e X10 verificados (check-in na página, código não cruza eventos, B não faz check-in
      no evento de A).
- [ ] `docker compose --profile testes run --rm testes pytest -q /testes/test_f6_checkin.py` e
      `./scripts/gates.sh` passam na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra F8-C1/X16:** se o check-in mexer no `status`, o painel deixa de contar o ingresso em
  Confirmados (F8-C1 exige que Confirmados **inclua** quem fez check-in).
- **Quebra X09 com F5:** se o lookup ignorar o `evento_id`, o código de um evento passa no check-in de
  outro, e o código que F5 devolve não é mais "por evento".
- **Quebra F6-C3/X17:** gravar check-in novamente num evento cancelado ou reescrever o timestamp
  desalinha a contagem de Check-ins do painel.
- **Fura R13 (X10):** sem `exigir_evento_do_organizador`, o organizador B opera o evento de A.
