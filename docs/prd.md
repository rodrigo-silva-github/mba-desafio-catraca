# PRD — Catraca (MVP de venda de ingressos)

Versão 1.0 · este PRD é a fonte da verdade do escopo. As regras de negócio são as do brief da
fundadora e aparecem aqui com os identificadores `R01`–`R13`; cada critério de aceite cita ao menos uma
regra, e cada regra aparece em ao menos um critério.

## 1. Problema e objetivo do produto

A Catraca vende ingressos para eventos pequenos (shows em bar, workshops, meetups). A primeira
tentativa de MVP foi feita feature a feature e cada uma passou isolada, mas o conjunto quebrou: evento
cancelado continuava liberando entrada, o painel somava estorno como receita e um show de 100 lugares
vendeu 112 ingressos. Este PRD existe para que isso não se repita: ele declara **o que cada feature
provê, o que consome e como o handoff é verificado**, não apenas o que cada tela faz.

Objetivo do MVP: um organizador cria e publica um evento, um participante (ou um parceiro pela API)
compra um ingresso, o pagamento é decidido por um gateway externo de forma assíncrona, e o organizador
faz check-in, cancela e acompanha o painel — com as regras valendo **quando as features se encontram**.

### Fora de escopo do produto (o brief)

Deploy e qualquer ambiente além do local; gateway de pagamento real, e-mail e notificações; app mobile
e qualidade visual; cadastro de organizador pelo produto; mais de um ingresso por compra, mapa de
assentos, cancelamento ou transferência de ingresso pelo participante; atualização em tempo real
(recarregar a página basta); regra de fuso horário.

## 2. Atores

| Ator | Como entra | O que faz |
|---|---|---|
| Visitante | sem login | vê a vitrine de eventos publicados e não cancelados |
| Participante | cria a própria conta (nome, e-mail e senha) | entra, sai, compra ingressos na vitrine e vê "Meus ingressos" |
| Organizador | somente pela seed (não se cadastra pelo produto) | cria, edita, publica, cancela, faz check-in e vê o painel dos próprios eventos |
| Parceiro | sistema externo, autenticado por `X-Api-Key` | lista eventos à venda, compra um ingresso e consulta um ingresso pela API |

## 3. Modelo de dados canônico

Estes são os dois únicos vocabulários de estado do sistema; qualquer feature que os use deve falar
exatamente estas strings.

### Status do evento (campo `events.status`)

| Rótulo na interface | Valor | Quando se aplica |
|---|---|---|
| Rascunho | `draft` | todo evento nasce assim (R02) |
| Publicado | `published` | apto a aparecer na vitrine, na API e a aceitar compras (R02) |
| Cancelado | `cancelled` | cancelado pelo organizador, irreversível (R11) |

### Status do ingresso (campo `tickets.status`)

| Rótulo na interface | Valor | Quando se aplica |
|---|---|---|
| Pendente | `pending` | compra criada, aguardando a resposta do gateway (R06) |
| Confirmado | `confirmed` | o gateway aprovou (R08) |
| Recusado | `declined` | o gateway recusou; a vaga é liberada (R08) |
| Cancelado | `cancelled` | estava pendente quando o evento foi cancelado (R11) |
| Estornado | `refunded` | estava confirmado quando o evento foi cancelado (R11) |

Ter passado pelo check-in **não é status**: é o campo à parte `tickets.checked_in_at` (na API,
`checkedIn`) (R10, R12).

### Regras de derivação (não são colunas, são contas)

- `vagas_ocupadas(evento)` = ingressos com status `pending` **ou** `confirmed` (R05).
- `vagas_disponiveis(evento)` = `evento.lotacao - vagas_ocupadas`, e **zero** se o evento está
  cancelado (R05).
- `receita(evento)` = soma de `tickets.price_cents` dos ingressos `confirmed` (R12). Cada ingresso
  guarda **o preço vigente no momento da compra** (R03), então mudar o preço do evento não reescreve o
  passado.

## 4. Features

Cada feature é um recorte entregável por um agente, com ID estável, o que **provê** e o que **consome**.
Os caminhos dos artefatos seguem `features/<ID>-<slug>/{spec.md,plano.md,contrato.md,relatorios/}`.

### F1 — Eventos: criação, edição e publicação

- **Provê:** o recurso Evento com seus invariantes (R01, R02, R03), a listagem pública usada pela
  vitrine e pela API de parceiros (R02), e a página de gestão com URL própria (R04).
- **Consome:** identidade e sessão do organizador de **F2** (E01); a contagem de **vagas ocupadas** de
  **F4** (`vagas_ocupadas`, E19), usada na listagem — para dizer que o evento esgotou — e no ramo de R03
  de `editar_evento`, para recusar uma lotação menor que o ocupado.
- **Regras:** R01, R02, R03, R04.

### F2 — Contas, sessão e escopo de acesso

- **Provê:** cadastro de participante, entrada, saída, sessão persistida, e as guardas de autorização
  `exigir_participante` / `exigir_organizador`; o recorte por organizador (R13) entregue como
  dependência reutilizável pelas features que expõem página de gestão.
- **Consome:** o carregamento do evento de **F1** (`carregar_evento`, E20), dentro de
  `exigir_evento_do_organizador`, para devolver `404` quando o evento não é do organizador logado. É uma
  **leitura**, não uma posse: F2 continua sendo a base de identidade do sistema e não depende de F1 para
  existir.
- **Regras:** R13 (e o cadastro de participante do brief).

### F3 — Pagamentos: gateway simulado e resposta assíncrona

- **Provê:** o serviço de gateway simulado (decisão pelo final do cartão e atraso conforme a tabela do
  brief) e, no produto, o caminho de resposta assíncrona: solicitação de cobrança no momento da compra
  e recebimento do resultado por callback idempotente, aplicando `pending → confirmed` ou
  `pending → declined` (R08).
- **Consome:** o ingresso pendente criado por **F4**; o estado `cancelled` do evento de **F1**/**F7**
  para não ressuscitar ingresso de evento cancelado (R11).
- **Regras:** R06 (nascer pendente e ser respondido sem esperar o gateway), R08, R11 (resposta tardia
  não muda status).

### F4 — Vagas, compra na vitrine e Meus ingressos

- **Provê:** o inventário transacional de vagas (R05, R07) e a operação `abrir_compra`, que cria o
  ingresso pendente já ocupando vaga; a vitrine com a compra do participante; e "Meus ingressos"
  (R09).
- **Consome:** Evento e seu status/preço/lotação de **F1**; sessão do participante de **F2**; o
  resultado do pagamento de **F3**.
- **Regras:** R05, R06, R07, R08, R09.

### F5 — API de parceiros

- **Provê:** as três rotas de contrato fixo (`GET /api/partner/events`,
  `POST /api/partner/events/{eventId}/purchases`, `GET /api/partner/tickets/{ticketId}`) com
  autenticação por chave e a ordem de validação de erros.
- **Consome:** Evento publicado de **F1**; inventário e criação de ingresso de **F4**.
- **Regras:** R02, R05, R06, R07, R09.

### F6 — Check-in

- **Provê:** o check-in por código na página de gestão, com a lista ordenada de mensagens (R10), e o
  registro de check-in usado pelo painel.
- **Consome:** página de gestão de **F1**; ingresso (código, status, `checkedIn`) de **F4**; escopo do
  organizador de **F2**.
- **Regras:** R09, R10.

### F7 — Cancelamento do evento

- **Provê:** o cancelamento irreversível de evento publicado, com a transição em massa
  `confirmed → refunded` e `pending → cancelled` e a blindagem contra resposta tardia do gateway
  (R11), e o efeito de disponibilidade zero (R05).
- **Consome:** Evento publicado de **F1**; ingressos de **F4**; cobranças em voo de **F3**; escopo do
  organizador de **F2**.
- **Regras:** R05, R11.

### F8 — Painel do evento

- **Provê:** as seis contas do painel com as definições de R12 (confirmados, pendentes, check-ins,
  vagas disponíveis, receita pelo preço vigente de cada compra, estornados).
- **Consome:** página de gestão de **F1**; ingressos e preço de compra de **F4**; check-ins de **F6**;
  transições de cancelamento de **F7**; escopo do organizador de **F2**.
- **Regras:** R03, R05, R12.

## 5. Grafo de dependências

Aresta `X → Y` significa "Y consome algo que X provê". Toda aresta tem pelo menos um **critério
cross-feature** na seção 7.

```
                    F2 (contas, sessão, R13)
                     │  │  │  │  │  │
        ┌────────────┘  │  │  │  │  └──────────────┐
        │               │  │  │  └─────┐           │
        ▼               │  │  └──┐     │           │
  F1 (eventos) ─────────┼──┼─────┼─────┼────────┐  │
        │  │  │         │  │     │     │        │  │
        │  │  └────────►│  │     │     │        │  │
        │  │            │  │     │     │        │  │
        │  └──────────► F4 (vagas e compra) ◄────┼──┼── F3 (pagamentos)
        │                 │  │  │  │             │  │
        │                 │  │  │  └────────────►│  │
        │                 │  │  └───────────────►│  │
        │                 │  └──────────────────►│  │
        ▼                 ▼                      ▼  ▼
  F5 (API parceiros)  F6 (check-in)  F7 (cancelamento)  F8 (painel)
```

Arestas declaradas, com o artefato que atravessa:

| # | Aresta | O que atravessa (handoff) |
|---|---|---|
| E01 | F2 → F1 | sessão do organizador + `exigir_organizador` usado nas rotas de gestão |
| E02 | F1 → F4 | evento `published`/`cancelled`, `lotacao` e `price_cents` vigente |
| E03 | F2 → F4 | identidade do participante no ato da compra e na listagem "Meus ingressos" |
| E04 | F4 → F3 | ingresso `pending` + referência de cobrança |
| E05 | F3 → F4 | resultado do gateway aplicado ao ingresso (`confirmed`/`declined`) |
| E06 | F1 → F5 | listagem de eventos à venda com `availableSeats` |
| E07 | F4 → F5 | `abrir_compra` (vaga + ingresso pendente) a partir da API |
| E08 | F1 → F6 | página de gestão que hospeda o formulário de check-in |
| E09 | F4 → F6 | código, status e `checkedIn` do ingresso |
| E10 | F2 → F6 | guarda de organizador e recorte do evento próprio |
| E11 | F1 → F7 | transição `published → cancelled` |
| E12 | F4 → F7 | ingressos `pending`/`confirmed` a transicionar em massa |
| E13 | F3 → F7 | resposta tardia do gateway que não pode mudar status |
| E14 | F2 → F7 | guarda de organizador |
| E15 | F1 → F8 | painel renderizado na página de gestão |
| E16 | F4 → F8 | contagens por status e preço vigente por compra |
| E17 | F7 → F8 | contagem de estornados e disponibilidade zero |
| E18 | F2 → F8 | guarda de organizador |
| E19 | F4 → F1 | `vagas_ocupadas` (contagem de `pending` + `confirmed`), na listagem e no ramo de R03 de `editar_evento` |
| E20 | F1 → F2 | `carregar_evento`, lido pela guarda `exigir_evento_do_organizador` para recortar o evento do organizador |

Quais são as arestas que **não** seguem a ordem das ondas: E19 (F1, onda 1, lê de F4, onda 2) e E20 (duas
features da mesma onda, F2 lendo de F1). As duas existem porque `vagas_ocupadas` e `carregar_evento` estão
no **congelamento da seção 9**, antes de qualquer implementação: o que atravessa é a assinatura, e a
implementação de F4 veio depois sem mudá-la. Cada aresta tem o seu critério cross-feature na seção 7.2.

## 6. Ondas (waves)

Uma onda só começa quando as features das ondas anteriores estão na `main`. Dentro da onda, as features
são implementadas **ao mesmo tempo**, cada uma na sua branch/worktree, e integradas por PR.

| Onda | Features | Paralela? | Por quê nesta ordem |
|---|---|---|---|
| 1 | **F1, F2, F3** | **sim (3 features)** | há dependência declarada entre elas — F2 lê `carregar_evento` de F1 (E20), e F1 lê `vagas_ocupadas` de F4 (E19), que só chega na onda 2 —, mas todas passam por assinaturas **congeladas no alicerce** (seção 9), então cada uma avança sem esperar a implementação da outra. F3 é o gateway + caminho de resposta, e não lê nada das outras duas. |
| 2 | F4 | não | consome as três da onda 1 ao mesmo tempo; é onde o inventário transacional nasce e é o ponto de maior risco de R07. |
| 3 | **F5, F6** | **sim (2 features)** | ambas consomem F4 e atacam superfícies diferentes (API JSON × página de gestão). |
| 4 | **F7, F8** | **sim (2 features)** | as duas penduram na página de gestão e compartilham a transição de status do cancelamento; o handoff é o modelo de status congelado na onda 1. |

A onda 1 e as ondas 3 e 4 são paralelas; o requisito é de pelo menos uma, e há três.

## 7. Critérios de aceite

Convenções: "a vitrine" é `GET /`; "a página de gestão" é a URL própria do evento (R04); "o painel" é o
bloco de R12 na página de gestão. Todo critério é verificável por comando (HTTP, banco) ou por efeito
observável na interface. A coluna **Onda** diz quando ele passa a ser verificável.

### 7.1 Critérios por feature

#### F1 — Eventos

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F1-C1 | Criar evento com nome, início futuro, local, lotação ≥ 1 e preço > 0 grava o evento com status `draft` e o evento **não** aparece na vitrine nem em `GET /api/partner/events`. | R01, R02 | 1 |
| F1-C2 | Criar evento com data de início no passado é rejeitado sem gravar nada, tanto na criação quanto na edição. | R01 | 1 |
| F1-C3 | Criar evento com lotação 0 ou preço 0 é rejeitado. | R01 | 1 |
| F1-C4 | Publicar um evento `draft` o torna `published` e ele passa a aparecer na vitrine e em `GET /api/partner/events`. | R02 | 1 |
| F1-C5 | Reduzir a lotação abaixo das vagas ocupadas é rejeitado; aumentar é aceito. | R03 | 2 |
| F1-C6 | Mudar o preço de um evento não altera o valor de ingressos já comprados; compras posteriores usam o preço novo. | R03 | 2 |
| F1-C7 | Cada evento tem URL própria de gestão (R04) e ela é a mesma página que hospeda edição, publicação, cancelamento, check-in e painel. | R04 | 1 |

#### F2 — Contas, sessão e escopo

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F2-C1 | Um visitante cria conta de participante com nome, e-mail e senha, e passa a ver "Meus ingressos". | brief | 1 |
| F2-C2 | O mesmo e-mail não pode ser cadastrado duas vezes; senha errada não autentica. | brief | 1 |
| F2-C3 | O organizador da seed entra com as credenciais do README e só vê os eventos dele na área de organizador, inclusive quando digita a URL de gestão de um evento de outro organizador. | R13 | 1 |
| F2-C4 | Participante e visitante não acessam a área de organizador: o visitante é levado ao login e o participante recebe recusa, sem nenhum dado de evento vazar no corpo da resposta. | R13 | 1 |
| F2-C5 | Não existe rota de cadastro de organizador no produto. | R13 / fora de escopo | 1 |

#### F3 — Pagamentos

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F3-C1 | O gateway simulado decide pelo final do cartão: `0001` aprova, `0002` recusa, `0003` aprova, `0004` recusa e qualquer outro final recusa. | brief | 1 |
| F3-C2 | O atraso padrão segue a tabela do brief (`0001`/`0002` entre 2 s e 5 s; `0003`/`0004` entre 30 s e 40 s) e o modo padrão é o que o avaliador usa. | brief | 1 |
| F3-C3 | A compra é respondida ao cliente **sem esperar** o gateway: o ingresso nasce `pending` e a resposta HTTP sai antes da decisão. | R06 | 2 |
| F3-C4 | Quando o gateway aprova, o ingresso fica `confirmed`; quando recusa, fica `declined` e a vaga volta a ficar disponível. | R08 | 2 |
| F3-C5 | O callback do gateway é idempotente: a mesma resposta aplicada duas vezes não muda o estado depois da primeira. | R08 | 2 |
| F3-C6 | Resposta do gateway que chega depois do cancelamento do evento não altera o status do ingresso. | R11 | 4 |
| F3-C7 | O modo padrão roda sem nenhuma chave real de pagamento. | harness | 1 |
| F3-C8 | Cartão fora do formato de 16 dígitos é rejeitado **antes** de criar ingresso. | brief | 2 |

#### F4 — Vagas, compra e Meus ingressos

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F4-C1 | Compra na vitrine nasce `pending`, com código único, já ocupando vaga, e aparece em "Meus ingressos" com evento, status e código. | R05, R06, R09 | 2 |
| F4-C2 | Compra pendente ocupa vaga até a resposta do gateway; a recusa libera a vaga e a aprovação a mantém. | R05, R06, R08 | 2 |
| F4-C3 | Sem vaga disponível a vitrine exibe "Ingressos esgotados" no lugar da compra. | R07 | 2 |
| F4-C4 | As vagas ocupadas nunca passam da lotação, nem sob compras simultâneas: em duas rodadas independentes, 30 compras simultâneas num evento de lotação 5 produzem exatamente 5 respostas `202` e 25 `409`. | R05, R07 | 2 |
| F4-C5 | Em evento cancelado, as vagas disponíveis são zero. | R05, R11 | 4 |
| F4-C6 | O preço gravado no ingresso é o preço vigente no momento da compra. | R03 | 2 |

#### F5 — API de parceiros

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F5-C1 | `GET /api/partner/events` devolve só eventos publicados e não cancelados, com `id`, `name`, `startsAt`, `priceCents` e `availableSeats` conforme R05. | R02, R05 | 3 |
| F5-C2 | `POST .../purchases` devolve `202` com `ticketId`, `code` e `status: "pending"`. | R06 | 3 |
| F5-C3 | A ordem de validação dos erros é respeitada: corpo inválido `422 invalid_request`, depois evento inexistente/rascunho/cancelado `404 event_not_available`, depois falta de vaga `409 sold_out`. | R02, R07 | 3 |
| F5-C4 | `GET /api/partner/tickets/{ticketId}` devolve `ticketId`, `code`, `eventId`, `status`, `checkedIn` de qualquer canal de venda; ingresso inexistente responde `404 ticket_not_found`. | R09 | 3 |
| F5-C5 | Sem o cabeçalho `X-Api-Key` ou com chave inválida, as três rotas respondem `401 unauthorized`. | brief | 3 |
| F5-C6 | Compras pela API contam na lotação, no painel, no check-in e no cancelamento como as da vitrine. | R05, R12 | 3 |

#### F6 — Check-in

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F6-C1 | A primeira situação verdadeira da lista de R10, na ordem, define a mensagem exata: `Ingresso inválido para este evento`, `Evento cancelado`, `Ingresso não confirmado`, `Ingresso já utilizado`, `Entrada liberada`. | R10 | 3 |
| F6-C2 | O check-in de um ingresso `confirmed` grava `checkedIn` e o painel passa a contar Check-ins 1. | R10, R12 | 3 |
| F6-C3 | O mesmo código não libera entrada duas vezes. | R10 | 3 |
| F6-C4 | Ingresso `pending` responde `Ingresso não confirmado` e não é marcado como utilizado. | R10 | 3 |

#### F7 — Cancelamento

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F7-C1 | Cancelar um evento publicado o tira da vitrine e da API, e compras posteriores pela API respondem `404 event_not_available`. | R11 | 4 |
| F7-C2 | Em até 10 segundos, ingressos `confirmed` viram `refunded` e `pending` viram `cancelled`. | R11 | 4 |
| F7-C3 | O cancelamento é irreversível: o evento não pode ser editado nem republicado. | R11 | 4 |
| F7-C4 | Só o organizador dono cancela; outro organizador não. | R11, R13 | 4 |

#### F8 — Painel

| ID | Critério | Regra | Onda |
|---|---|---|---|
| F8-C1 | Confirmados conta `confirmed` **inclusive** os que já passaram pelo check-in; Check-ins conta só os confirmados com check-in. | R12 | 4 |
| F8-C2 | Receita soma o preço vigente de cada compra confirmada, não o preço atual do evento. | R03, R12 | 4 |
| F8-C3 | Estornados conta `refunded` e não entra em Confirmados nem em Receita. | R12 | 4 |
| F8-C4 | Vagas disponíveis no painel é o mesmo número de R05, zero em evento cancelado. | R05, R12 | 4 |
| F8-C5 | Os seis números do painel batem com o estado dos ingressos no fim do fluxo do avaliador. | R12 | 4 |

### 7.2 Critérios cross-feature (um por aresta do grafo)

| ID | Aresta | Critério cross-feature | Regra |
|---|---|---|---|
| X01 | E01 F2→F1 | Logado como organizador da seed, `GET` da URL de gestão responde o formulário de edição do evento dele; deslogado, a mesma URL não devolve o formulário nem o nome do evento. | R13, R04 |
| X02 | E02 F1→F4 | Publicar o evento o faz aparecer na vitrine com o preço e a lotação cadastrados, e a primeira compra grava exatamente esse preço no ingresso. | R02, R03, R06 |
| X03 | E03 F2→F4 | Ao comprar, o ingresso aparece em "Meus ingressos" **do participante que comprou**, e não na lista de outro participante. | R09 |
| X04 | E04 F4→F3 | Imediatamente após a compra o ingresso está `pending` e o gateway já recebeu a solicitação de cobrança referente a ele. | R06 |
| X05 | E05 F3→F4 | Com o cartão final `0001`, o ingresso sai de `pending` para `confirmed` em até 5 s e passa a contar em Confirmados do painel. | R08, R12 |
| X06 | E06 F1→F5 | Um evento `draft` não aparece em `GET /api/partner/events`; ao ser publicado, aparece na mesma chamada com `availableSeats` igual a R05. | R02, R05 |
| X07 | E07 F4→F5 | Compra feita pela API consome uma vaga: a listagem seguinte do mesmo evento tem `availableSeats` uma unidade menor. | R05, R06 |
| X08 | E08 F1→F6 | A página de gestão do evento tem o formulário de check-in; em evento cancelado, a mensagem `Evento cancelado` aparece no lugar do campo. | R04, R10 |
| X09 | E09 F4→F6 | O código exibido em "Meus ingressos" é o código que o check-in aceita, e ele não é aceito no check-in de outro evento. | R09, R10 |
| X10 | E10 F2→F6 | O organizador B não consegue fazer check-in no evento do organizador A. | R13, R10 |
| X11 | E11 F1→F7 | Só evento `published` pode ser cancelado; cancelar um `draft` é recusado. | R02, R11 |
| X12 | E12 F4→F7 | Os ingressos que o cancelamento transiciona são exatamente os que F4 criou para aquele evento: confirmados viram estornados, pendentes viram cancelados, e os já `declined` não mudam. | R11 |
| X13 | E13 F3→F7 | A compra com cartão final `0004` feita logo antes do cancelamento continua `cancelled` 45 s depois, quando o gateway responde "recusado". | R11 |
| X14 | E14 F2→F7 | O organizador B recebe recusa ao tentar cancelar o evento de A, e o evento de A continua publicado. | R13, R11 |
| X15 | E15 F1→F8 | O painel aparece na mesma página de gestão do evento, para o organizador dono. | R04, R12 |
| X16 | E16 F4→F8 | Depois de três compras confirmadas de R$ 100, R$ 100 e R$ 150 no mesmo evento, o painel mostra Confirmados 3 e Receita R$ 350,00. | R03, R12 |
| X17 | E17 F7→F8 | No evento cancelado, o painel mostra Estornados igual ao número de confirmados antes do cancelamento e Vagas disponíveis 0. | R05, R11, R12 |
| X18 | E18 F2→F8 | O organizador B não vê nenhum número do painel de um evento de A, nem pela lista nem pela URL direta. | R13, R12 |
| X19 | E19 F4→F1 | Com duas vagas ocupadas — uma `confirmed` e uma `pending` (que ocupa, R05) —, reduzir a lotação do evento para 1 é recusado e para 2 é aceito: a conta que F1 usa é a que F4 deriva. | R03, R05 |
| X20 | E20 F1→F2 | O organizador B, logado, recebe `404` **sem o nome do evento** na URL de gestão do evento de A — e não `403`, que denunciaria a existência do recurso —, enquanto A recebe o formulário: a guarda de F2 recorta o evento pelo carregamento de F1. | R13, R04 |

### 7.3 Cobertura das regras

| Regra | Critérios que a citam |
|---|---|
| R01 | F1-C1, F1-C2, F1-C3 |
| R02 | F1-C1, F1-C4, F5-C1, F5-C3, X02, X06, X11 |
| R03 | F1-C5, F1-C6, F4-C6, F8-C2, X02, X16, X19 |
| R04 | F1-C7, X01, X08, X15, X20 |
| R05 | F4-C1, F4-C2, F4-C4, F4-C5, F5-C1, F5-C6, F8-C4, X06, X07, X17, X19 |
| R06 | F3-C3, F4-C1, F4-C2, F5-C2, X02, X04, X07 |
| R07 | F4-C3, F4-C4, F5-C3 |
| R08 | F3-C4, F3-C5, F4-C2, X05 |
| R09 | F4-C1, F5-C4, X03, X09 |
| R10 | F6-C1, F6-C2, F6-C3, F6-C4, X08, X09, X10 |
| R11 | F3-C6, F4-C5, F7-C1, F7-C2, F7-C3, F7-C4, X11, X12, X13, X14, X17 |
| R12 | F5-C6, F6-C2, F8-C1, F8-C2, F8-C3, F8-C4, F8-C5, X05, X15, X16, X17, X18 |
| R13 | F2-C3, F2-C4, F2-C5, F7-C4, X01, X10, X14, X18, X20 |

## 8. Fora de escopo do projeto (não do produto)

Decisões conscientes de recorte desta entrega:

- **Um único processo web.** A vitrine, a página de gestão e a API de parceiros são servidas pelo mesmo
  serviço; `$WEB` e `$API` são o mesmo host, e a API vive sob `/api/partner`. Separar em dois serviços
  não muda nenhuma regra e dobraria o caminho de subida.
- **Sem framework de front-end.** As telas são HTML renderizado no servidor com Jinja2 e um CSS
  pequeno; nenhum critério avalia design, e um SPA adicionaria uma stack a mais para o avaliador rodar.
- **Sem fila nem broker.** A resposta assíncrona do gateway é um callback HTTP para o próprio produto
  (ver ADR 0003); um broker seria mais uma peça de infraestrutura sem regra que o exija.
- **Sem cadastro de organizador, sem recuperação de senha, sem edição de perfil.**
- **Sem cancelamento de ingresso pelo participante, sem transferência, sem mais de um ingresso por
  compra, sem mapa de assentos.**
- **Sem tempo real**: nenhuma tela usa websocket ou polling automático; recarregar a página é aceito.
- **Sem deploy, sem TLS, sem domínio.** Tudo em `localhost`, em Docker.
- **Autenticação de parceiro por chave estática de ambiente**, não por OAuth: o contrato fixo do brief
  só exige `X-Api-Key`.
- **Uma moeda, sem fuso configurável** (o instante é guardado em UTC e exibido no fuso do processo).

## 9. Interfaces congeladas (o handoff)

O que permite a onda 1 ser paralela é o **congelamento das assinaturas** no commit de alicerce, antes
de qualquer implementação. Nenhuma feature da onda 1 pode mudar estas assinaturas; mudanças exigem uma
PR de alicerce separada e uma nova rodada de avaliação das features afetadas.

| Interface | Assinatura | Provê |
|---|---|---|
| `dominio.modelos` | `Evento`, `Ingresso`, `Usuario` (dataclasses) | alicerce |
| `dominio.estados` | constantes `EVENTO_*`, `INGRESSO_*` e os rótulos pt-BR | alicerce |
| `dominio.identificadores` | `novo_evento_id()`, `novo_ingresso_id()`, `novo_codigo()` | alicerce |
| `eventos.servico` | `criar_evento`, `editar_evento`, `publicar_evento`, `listar_eventos_do_organizador`, `listar_eventos_publicos`, `carregar_evento` | F1 |
| `contas.servico` | `criar_conta_participante`, `autenticar`, `usuario_atual`, `iniciar_sessao`, `encerrar_sessao` | F2 |
| `contas.guardas` | `exigir_participante`, `exigir_organizador`, `exigir_evento_do_organizador` | F2 |
| `compra.inventario` | `vagas_ocupadas`, `vagas_disponiveis`, `abrir_compra` | F4 |
| `pagamentos.cliente` | `solicitar_cobranca(ingresso, evento)` | F3 |
| `pagamentos.webhook` | `aplicar_resultado(conn, referencia, resultado)` | F3 |
| `checkin.servico` | `registrar_check_in(conn, evento_id, codigo) -> str` | F6 |
| `cancelamento.servico` | `cancelar_evento(conn, evento_id, organizador_id) -> Evento` | F7 |
| `painel.servico` | `calcular_painel(conn, evento) -> Painel` | F8 |

## 10. Rastreamento de R07 sob concorrência

R07 é a regra que derrubou a primeira tentativa (112 ingressos para 100 lugares) e o brief diz que
pesquisar como garanti-la faz parte do desafio. A decisão está no ADR 0002 e o critério é F4-C4; em
resumo: as vagas ocupadas são **derivadas** (`count` de `pending`+`confirmed`), nunca uma coluna
contadora, e a criação de ingresso acontece dentro de uma transação que trava a linha do evento
(`SELECT … FOR UPDATE`), o que serializa as compras concorrentes daquele evento. A prova é o teste de
rajada, que roda três rodadas em eventos novos e confere tanto as respostas HTTP quanto o banco.
