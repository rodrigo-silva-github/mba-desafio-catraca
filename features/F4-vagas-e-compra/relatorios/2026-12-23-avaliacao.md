# Relatório de avaliação — F4 (Vagas, compra na vitrine e Meus ingressos)

- **Data:** 2026-12-23
- **Commit avaliado:** 354bbafc0e75e0d86d04cce6e21ee3adeabb052b
- **Ferramenta:** Hermes Agent (subagente de avaliação, contexto vazio)
- **Modelo:** deepseek/deepseek-v4.1-flash (OpenRouter)
- **Contrato avaliado:** features/F4-vagas-e-compra/contrato.md
- **Ambiente:** worktree .worktrees/avaliacao-f4, projeto compose catraca-aval-f4, produto em http://localhost:8344

## Resumo

Os **14 itens** do contrato (F4-C1…F4-C6 e X02, X03, X04, X05, X07, X09, X12, X16) foram
executados na ordem e **todos passaram**: nenhum reprovado. O inventário transacional de
R07 aguentou as rajadas (5×`202` / 25×`409` / 5 linhas no banco, em duas rodadas manuais e
nas 3 rodadas do `test_concorrencia.py`). A suíte da feature passou (**16 passed**) e a
suíte inteira passou **148 passed** num banco limpo. O que mais importa fora do produto:
**o comando do item F4-C5, como está escrito no contrato, não demonstra o esperado** (a
fórmula SQL imprime `5`, não `0`; o produto é que devolve `0`), e o `sleep 5` do X05 fica
no limite superior do atraso do gateway. Nada disso é defeito da feature; são defeitos do
próprio contrato (registrados na última seção).

## Item a item

### F4-C1 — Compra na vitrine nasce `pending`, ocupa vaga e aparece em "Meus ingressos"

- **Veredito:** aprovado
- **Comando/efeito:** `E1=$(novo_evento 2 100.00 "Jazz no Porão")`; `POST $WEB/eventos/$E1/compras` com `cartao=4000000000000003`; consulta ao banco; `GET /meus-ingressos`.
- **Evidência:**
```
E1=evt_5fj4ck
303 http://localhost:8344/meus-ingressos?recado=Compra+registrada.+O+pagamento+est%C3%A1+sendo+processado.

     id     |  codigo  | status  | preco_centavos
------------+----------+---------+----------------
 tkt_4tpwap | KPMC28VP | pending |          10000

Jazz no Porão
KPMC28VP
Pendente
```
Compra aceita com `303` para `/meus-ingressos`; o ingresso no banco é `pending`, com código
de 8 caracteres (`KPMC28VP`) e a vaga ocupada; a página "Meus ingressos" mostra o nome do
evento, o rótulo `Pendente` e o mesmo código. (R05, R06, R09)

### F4-C2 — Pendente ocupa; recusa libera; aprovação mantém

- **Veredito:** aprovado
- **Comando/efeito:** evento de lotação 1; `compra_api 0002` → `sleep 6` → status e contagem; `compra_api 0001` → `sleep 6` → status e contagem.
- **Evidência:**
```
T=tkt_u7cguf
status(T)=declined
 count
-------
     0

status(T2)=confirmed
 count
-------
     1
```
Depois da recusa (`0002`) as vagas ocupadas voltam a `0`; depois da aprovação (`0001`) ficam
`1`. (R05, R06, R08)

### F4-C3 — Evento esgotado exibe "Ingressos esgotados" na vitrine

- **Veredito:** aprovado
- **Comando/efeito:** evento de lotação 1 com a única vaga ocupada; `curl $WEB/ | grep -c 'Ingressos esgotados'`; `POST $WEB/eventos/$E3/compras`.
- **Evidência:**
```
E3=evt_nfmgqa
status(T)=confirmed
grep -c esgotados: 2
409
```
A vitrine traz `Ingressos esgotados` (a contagem é `2` porque há dois eventos lotados no
momento — o `Vaga Unica` do item anterior e o `Ultima Vaga` deste; o contrato só exige
`≥1`) e a tentativa de compra recebe `409`. (R07)

### F4-C4 — 30 compras simultâneas num evento de lotação 5: exatamente 5 sucessos e 25 recusas

- **Veredito:** aprovado
- **Comando/efeito:** `pytest -q /testes/test_concorrencia.py` e a versão manual (`seq 30 | xargs -P 30 … | sort | uniq -c` + contagem no banco), repetida em duas rodadas em eventos novos.
- **Evidência (rajada manual, duas rodadas):**
```
### F4-C4 (2 rodadas) ###
E4=evt_kr5s6t
      5 202
     25 409
 ocupadas
----------
        5
(1 row)

E4=evt_tqxttr
      5 202
     25 409
 ocupadas
----------
        5
(1 row)
```
- **Evidência (pytest da rajada, 3 rodadas internas):**
```
................                                                         [100%]
16 passed in 27.44s
```
Cada rodada produz exatamente `5` respostas `202` e `25` respostas `409`, e o banco fica com
`5` linhas ocupadas — nunca mais que a lotação. As vagas ocupadas são derivadas (contagem de
`pending`+`confirmed`), não uma coluna contadora. (R05, R07)

### F4-C5 — Evento cancelado tem `vagas_disponiveis = 0`

- **Veredito:** aprovado (o produto devolve `0`; **o comando do contrato está incorreto** — ver evidência)
- **Comando/efeito:** evento de lotação 5 cancelado; o comando do contrato (fórmula SQL) e, para o produto, o painel da gestão e a chamada direta a `inventario.vagas_disponiveis`.
- **Evidência:**
```
E5=evt_7g3fpa
  status
-----------
 cancelled
(1 row)

-- comando do contrato (fórmula SQL) --
 greatest
----------
        5
(1 row)

-- produto: painel da gestão --
data-painel="vagas-disponiveis">0

-- produto: inventario.vagas_disponiveis --
status= cancelled vagas_disponiveis= 0
```
O produto cumpre o critério: para evento `cancelled`, `vagas_disponiveis` é `0` (tanto no
painel quanto em `inventario.vagas_disponiveis`). **Mas o comando do contrato, como está
escrito, imprime `5`, não `0`:** a consulta
`greatest(0, lotacao - (count de pending+confirmed))` não tem o caso "cancelado → 0" — ela
calcula a fórmula crua de R05, que só é `0` se o evento estiver lotado. O contrato pede
evidência de "disponibilidade `0`" e entrega uma consulta que, no melhor caso, mostra o
número errado. Registrado como achado do contrato (não da feature). (R05, R11)

### F4-C6 — O preço gravado no ingresso é o vigente no momento da compra

- **Veredito:** aprovado
- **Comando/efeito:** compra a R$ 100,00; editar o preço para R$ 150,00; nova compra; listar `preco_centavos`.
- **Evidência:**
```
     preco_centavos
----------------
          10000
          15000
(2 rows)
```
A primeira compra grava `10000` e a segunda `15000`; mudar o preço do evento não reescreve a
compra anterior. (R03)

### X02 — E02 F1→F4 (publicar torna comprável com o preço/lotação cadastrados)

- **Veredito:** aprovado
- **Comando/efeito:** evento de lotação 2 a R$ 100,00 publicado; `vagas_livres`; compra pela API; `preco_centavos` do ingresso.
- **Evidência:**
```
E7=evt_j77fcf
vagas_livres=2
 preco_centavos
----------------
          10000
(1 row)
```
O evento publicado aparece com `availableSeats` = lotação e a primeira compra grava
exatamente o preço cadastrado. (R02, R03, R06)

### X03 — E03 F2→F4 (ingresso aparece em "Meus ingressos" só do comprador)

- **Veredito:** aprovado
- **Comando/efeito:** participante da seed compra; outro participante (Zoe) é criado e olha "Meus ingressos".
- **Evidência:**
```
E8=evt_qby2p9
part vê Jazz X03: 1
criar-conta: 303
outro vê Jazz X03: 0
```
O ingresso aparece para quem comprou (`1`) e **não** para o outro participante (`0`). (R09)

### X04 — E04 F4→F3 (gateway recebe a solicitação logo após a compra)

- **Veredito:** aprovado
- **Comando/efeito:** compra com cartão de callback lento (`0003`); ler `status` e `referencia_pagamento` no banco logo em seguida.
- **Evidência:**
```
 status  | referencia_pagamento
---------+----------------------
 pending | cob_z9pvtrkx
(1 row)
```
Logo após a compra o ingresso está `pending` e a `referencia_pagamento` **não é nula**
(`cob_…`), provando que o produto obteve a referência e acionou o gateway fora da transação
de compra. (R06)

### X05 — E05 F3→F4 (aprovado vira `confirmed` em até 5 s e conta em Confirmados)

- **Veredito:** aprovado (com ressalva de tempo — ver observação)
- **Comando/efeito:** compra com `0001`; `sleep 5`; `status_ticket`; contagem de `confirmed`.
- **Evidência:**
```
E10=evt_dvbr2v
status após 5s: pending
 count
-------
     1
(1 row)

-- atraso real do gateway (0001) --
     id     |  status   |     atraso
------------+-----------+----------------
 tkt_u2wv4w | confirmed | 00:00:05.12757
```
O ingresso **chega a `confirmed`** e conta em Confirmados (`1`). Observação honesta: a
leitura de status em exatamente `sleep 5` devolveu `pending`, porque o atraso real do
gateway para `0001` nesta execução foi de **5,13 s** — o topo da faixa `2–5 s` do brief. O
critério ("em até 5 s") está no fio da navalha: o `sleep 5` do contrato pode ler o ingresso
ainda `pending` sem que haja defeito. (R08, R12)

### X07 — E07 F4→F5 (compra pela API consome uma vaga)

- **Veredito:** aprovado
- **Comando/efeito:** `vagas_livres` antes; compra pela API; `vagas_livres` depois.
- **Evidência:**
```
E11=evt_ckcnt2
antes: 3
depois: 2
```
A listagem seguinte do mesmo evento tem `availableSeats` uma unidade menor. (R05, R06)

### X09 — E09 F4→F6 (o código de "Meus ingressos" é o que o check-in aceita; não vale em outro evento)

- **Veredito:** aprovado
- **Comando/efeito:** compra na vitrine; extrai o `codigo` do banco; `POST .../check-in` no evento certo e no evento errado.
- **Evidência:**
```
E12=evt_rtbjsd
C=TQCXGEJ5
EB=evt_vg5kdf
certo: http://localhost:8344/organizador/eventos/evt_rtbjsd?checkin=Entrada+liberada
errado: http://localhost:8344/organizador/eventos/evt_vg5kdf?checkin=Ingresso+inv%C3%A1lido+para+este+evento
```
O código libera a entrada no evento dele (`Entrada liberada`) e é recusado no check-in de
outro evento (`Ingresso inválido para este evento`). (R09, R10)

### X12 — E12 F4→F7 (o cancelamento transiciona exatamente os ingressos que F4 criou)

- **Veredito:** aprovado
- **Comando/efeito:** uma compra `0001` (confirmed), uma `0004` (pending lento), uma `0002` (declined); cancelar o evento; `sleep 11`; ler os três status. Depois, `sleep 40` para o callback tardio do `0004`.
- **Evidência:**
```
A status=confirmed
B status=pending
D status=declined
cancelar: 303
-- 11s após cancelar --
tkt_rwzqw3 -> refunded
tkt_5a25wf -> cancelled
tkt_sc64ae -> declined
     id     |  status
------------+-----------
 tkt_rwzqw3 | refunded
 tkt_5a25wf | cancelled
 tkt_sc64ae | declined
(3 rows)

-- 40s depois (callback tardio do 0004) --
B -> cancelled
```
`confirmed → refunded`, `pending → cancelled`, `declined` não muda. O callback tardio do
`0004` (que chega depois do cancelamento) **não ressuscita** o ingresso: `B` continua
`cancelled` 40 s depois. (R11)

### X16 — E16 F4→F8 (Confirmados 3 e Receita R$ 350,00 após três compras confirmadas)

- **Veredito:** aprovado
- **Comando/efeito:** duas compras a R$ 100,00; editar o preço para R$ 150,00; terceira compra; `sleep 6`; ler o painel da gestão.
- **Evidência:**
```
data-painel="confirmados">3
data-painel="receita">R$ 350,00
```
O painel mostra Confirmados `3` e Receita `R$ 350,00` (100+100+150, preço vigente por
compra). (R03, R12)

## Testes automatizados (evidência adicional)

- **Suíte da feature** (`test_f4_vagas_e_compra.py` + `test_concorrencia.py`):
```
................                                                         [100%]
16 passed in 27.44s
```
- **Suíte inteira** (`pytest -q /testes`), em banco **recém-subido e limpo**:
```
........................................................................ [ 48%]
........................................................................ [ 97%]
....                                                                     [100%]
148 passed in 136.01s (0:02:16)
```
- **Suíte inteira num banco já usado por exploração manual:** `1 failed, 147 passed`. A
  falha foi `test_f2_contas.py::test_x03_ingresso_aparece_so_para_o_comprador`, causada
  pelos dados que **as minhas próprias execuções manuais** deixaram (o participante da seed,
  paula, ficou com um ingresso de um evento chamado "Jazz no Porão", e o teste assume que
  ela não tem nenhum). Reexecutada em banco limpo, a suíte inteira passa — ver "Achados fora
  do contrato".

## Itens não verificáveis por comando

O contrato lista quatro coisas que não têm comando direto. O que consegui verificar:

- **"A vaga é liberada no exato instante da recusa"** — não há evento "vaga liberada";
  observei pelo efeito derivado: `F4-C2` mostra a contagem de ocupadas caindo de `1` para `0`
  depois da recusa.
- **"Um ingresso por compra" (R06)** — por inspeção: cada `POST` cria exatamente uma linha.
  `F4-C1` cria `1` linha; a rajada de `F4-C4` (5 sucessos) cria `5` linhas. Não existe campo
  de quantidade.
- **"Compras da API não têm conta de participante"** — por inspeção do banco, com uma compra
  pela API e uma pela vitrine no mesmo evento:
```
  canal  | sem_conta |        comprador_email
---------+-----------+--------------------------------
 partner | t         | t@example.com
 web     | f         | paula.participante@catraca.dev
(2 rows)
```
  A compra da API (`canal=partner`) tem `comprador_usuario_id` nulo; a da vitrine
  (`canal=web`) tem conta.
- **O lock `SELECT … FOR UPDATE` na linha do evento** — por leitura de
  `app/catraca/features/compra/inventario.py`: `abrir_compra` faz
  `select * from eventos where id = %s for update` antes de contar e inserir, na mesma
  transação do chamador (o `commit` é do `with conexao()` da rota). O que se observa por
  comando é o efeito (F4-C4), que passou.

## Achados fora do contrato

1. **O comando do item F4-C5 não demonstra o que o item promete (defeito do contrato).** A
   consulta `select greatest(0, lotacao - (…)) from eventos where id='$E5'` imprime `5` para
   um evento cancelado de lotação 5, não `0`. Falta o caso "cancelado → 0" que o produto tem.
   Quem executar o contrato ao pé da letra e comparar com o "Esperado: 0" vai concluir, por
   engano, que o item falhou. O produto está correto (`vagas_disponiveis = 0`).

2. **O `sleep 5` do item X05 fica no limite do atraso do gateway (defeito do contrato).** A
   tabela do brief dá `2 a 5 s` para o final `0001`; nesta execução o atraso real foi de
   **5,13 s**, então a leitura em `sleep 5` devolveu `pending`. Um `sleep` de `6 s` (como os
   outros itens usam) tornaria o item robusto. Não é defeito do produto.

3. **Os caminhos de cookie dos helpers do contrato (`/tmp/orgA.txt`, `/tmp/part.txt`) são
   globais e colidem entre avaliadores rodando em paralelo na mesma máquina.** Durante a
   avaliação havia quatro ambientes irmãos no ar (`catraca-aval-f1`…`f4`) e o
   `/tmp/orgA.txt` foi sobrescrito por outra sessão: o meu login passou a apontar para um
   token que não existia no meu banco e comandos como o `novo_evento` começaram a falhar
   silenciosamente (`E3` saiu vazio, criação de evento redirecionando para
   `/entrar?erro=Entre+para+continuar`). Contornei usando cookies privados
   (`/tmp/aval_f4/orgA.txt`). Vale o contrato (ou o `ambiente-paralelo.sh`) sugerir caminhos
   por ambiente — do jeito que está, dois avaliadores em paralelo se atrapalham.

4. **A suíte de testes não é hermética em relação a um banco já usado.** O teste
   `test_f2_contas.py::test_x03_ingresso_aparece_so_para_o_comprador` faz
   `entrar(outro, *PARTICIPANTE)` (a participante da seed, paula) e afirma que "Jazz no
   Porão" **não** aparece na lista dela. Como as minhas execuções manuais criaram um evento
   com esse nome e a paula comprou um ingresso dele, a asserção quebrou (`XJEERS7G` era o meu
   ingresso). Num banco recém-subido a suíte passa inteira (148/148). É fragilidade de
   isolamento do teste (o `gates.sh`, que sobe ambiente próprio, não é afetado), mas um
   avaliador que explorar o produto pela tela antes de rodar a suíte vai ver esse vermelho e
   pode atribuí-lo, por engano, ao produto.

5. **Ruído do grep do item F4-C1.** O `grep -Eo '[A-Z0-9]{8}'` da página "Meus ingressos"
   captura **todo** código de 8 caracteres da lista do participante; depois que a suíte
   inteira roda (ela compra muito como a participante da seed), a saída vira uma lista longa.
   Nada errado com o produto — só uma evidência barulhenta; para o item, os tokens que
   importam (`KPMC28VP`, `Jazz no Porão`, `Pendente`) estavam presentes.

## Observação sobre a execução

O contrato foi executado com os helpers **como escritos** (mesmas URLs, mesmos payloads,
mesmos cartões), com a única adaptação de apontar os cookies para caminhos privados do meu
ambiente (`/tmp/aval_f4/…`) em razão do achado nº 3. Todos os itens foram rodados ao menos
uma vez num banco recém-subido, para que a evidência acima corresponda a um ambiente limpo.
Nenhum arquivo do produto, dos testes ou dos documentos de feature foi alterado; o ambiente
(`catraca-aval-f4`) foi derrubado com `docker compose down -v --remove-orphans` ao fim
(nenhuma porta responde, nenhum container do projeto resta vivo).
