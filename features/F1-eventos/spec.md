# Spec — F1 Eventos

## Escopo desta spec

Esta spec decide **como** o recurso Evento existe no produto: o formato do formulário e os campos
gravados, em que camada R01 é validada, como `inicio` e o preço são representados, o que cada função
de `eventos.servico` faz (parâmetros, retorno, erros), como a listagem pública é filtrada (R02) e como a
página de gestão de URL própria (R04) é montada e protegida. Não decide o que a feature faz — isso é o
PRD — nem como a vaga é contada (F4) ou quem é o organizador (F2): a spec fixa só o recorte que a F1
provê e o que ela consome de F2 e F4.

## Decisões técnicas

1. **Uma página de gestão única por evento, em `GET /organizador/eventos/{evento_id}`.** Ela hospeda
   edição, publicação, cancelamento, check-in e painel (R04; X15 depende de ser a mesma página). Por que:
   R04 exige "endereço próprio"; uma página com todos os blocos é o handoff de E08/E15. Alternativa
   descartada: rotas separadas por ação (`/organizador/eventos/{id}/editar`,
   `/organizador/eventos/{id}/publicar`, …) — a URL própria deixaria de existir.

2. **`criar_evento` grava sempre `status='draft'` e ignora qualquer status vindo da requisição.** Por
   que: R02 diz que todo evento nasce rascunho. Alternativa descartada: aceitar `status` do formulário.

3. **Validação de R01 na camada de serviço, não só no HTML.** `criar_evento`/`editar_evento` levantam
   `ErroDeValidacao(motivo)` quando nome/local vazios, `lotacao < 1`, `preco_centavos <= 0` ou
   `inicio <= agora`; o tratador de erros do produto responde com a mensagem e status `400`.
   Por que: a regra precisa valer para a edição também (F1-C2) e não pode depender do navegador.
   Alternativa descartada: validar apenas no formulário.

4. **Datas em `timestamptz` (UTC no banco); o formulário usa `datetime-local`.** O valor é interpretado
   no fuso do processo (`TZ=America/Sao_Paulo`) ao gravar e exibido de volta no mesmo fuso. A comparação
   "início no futuro" é feita em UTC contra `now()`. Por que: PRD §8 — instante guardado em UTC e
   exibido no fuso do processo. Alternativa descartada: guardar naive sem fuso.

5. **Preço em centavos (`preco_centavos`) como inteiro.** O formulário recebe reais (`100`, `100,00` ou
   `100.00`) e converte para centavos; o valor exibido é formatado a partir dos centavos. Por
   que: R03/F4-C6 dependem de aritmética exata no preço gravado por compra. Alternativa descartada:
   `float`/`numeric` em reais — arredondamento em somas.

6. **`listar_eventos_publicos(conn)` filtra `status = 'published'`.** Como `cancelled` substitui
   `published` no mesmo campo, filtrar por `published` já exclui evento cancelado (R02). A função não
   calcula vagas: devolve o `Evento` e deixa `availableSeats`/disponibilidade para quem consome (F4/F5).
   Alternativa descartada: filtrar por `status <> 'cancelled'` — deixaria rascunho vazar.

7. **`editar_evento` recusa reduzir `lotacao` abaixo das vagas ocupadas e recusa editar evento
   `cancelled`.** O número de vagas ocupadas vem de `compra.inventario.vagas_ocupadas(conn, evento_id)`
   (F4, E02). Como F1 é onda 1 e F4 é onda 2, esse ramo só passa a exercer efeito a partir da onda 2 —
   o próprio PRD marca F1-C5 e F1-C6 como onda 2. Por que: R03 e R11. Alternativa descartada: manter um
   contador de vagas na tabela de eventos (a corrida que derrubou a 1ª tentativa).

8. **`publicar_evento` só transiciona `draft → published`.** Publicar um evento já `published` é no-op
   idempotente; publicar um `cancelled` é recusado (R11 — cancelamento irreversível). Alternativa
   descartada: permitir republicar cancelado.

9. **Acesso via SQL parametrizado com `psycopg` (sem ORM).** Uma conexão por requisição vem de
   `catraca.db.conexao()`; não há camada de repositório genérica. Alternativa descartada:
   SQLAlchemy — peso sem regra que o exija.

10. **As rotas de gestão são protegidas por F2, antes de carregar o evento.** Toda rota de gestão passa
    por `exigir_organizador(request)` e, quando precisa de um evento, por
    `exigir_evento_do_organizador(conn, evento_id, organizador_id)` (E01). A autorização roda **antes**
    de qualquer leitura do evento, para não vazar nome/números (F2-C3, F2-C4, X01). Alternativa
    descartada: checar o dono depois de carregar e responder com os dados — vazaria o evento de outro
    organizador.

11. **`carregar_evento` devolve `None` para id inexistente; não levanta.** Quem decide o status HTTP
    (404 na página, `404 event_not_available` na API) é o consumidor. Alternativa descartada: levantar
    `NaoEncontrado` dentro do serviço.

12. **IDs de evento com prefixo `evt_`** via `dominio.identificadores.novo_evento_id()`. Por que: o
    brief exige IDs string; o prefixo deixa o tipo legível na API.

## Interfaces

Assinaturas congeladas na seção 9 do PRD (interface `eventos.servico`). Comportamento de cada uma:

### Provê

- **`criar_evento(conn, organizador_id, *, nome, inicio, local, lotacao, preco_centavos) -> Evento`**
  - Grava um evento `draft` do organizador. `inicio` é `datetime` com fuso; `lotacao` inteiro ≥ 1;
    `preco_centavos` inteiro > 0. Gera `id = novo_evento_id()`.
  - Retorna o `Evento` criado.
  - Erros: `ErroDeValidacao` se nome/local vazios, `lotacao < 1`, `preco_centavos <= 0` ou `inicio` no
    passado (R01). Nada é gravado quando levanta.

- **`editar_evento(conn, evento_id, *, nome, inicio, local, lotacao, preco_centavos) -> Evento`**
  - Atualiza os campos mantendo `status`. Aplica as mesmas validações de R01.
  - Erros: `ErroDeValidacao` (R01); `ErroDeValidacao` também se `lotacao < vagas_ocupadas` (R03, via F4);
    e `ErroDeValidacao` se o evento está `cancelled` (R11). Não grava parcialmente.

- **`publicar_evento(conn, evento_id) -> Evento`**
  - `draft → published`. Idempotente se já `published`.
  - Erros: `ErroDeValidacao` se `cancelled`. Retorna o `Evento` resultante.

- **`listar_eventos_do_organizador(conn, organizador_id) -> list[Evento]`**
  - Eventos do organizador, em qualquer status, mais recentes primeiro. Base da área de organizador
    (R13). Não inclui eventos de outro organizador.

- **`listar_eventos_publicos(conn) -> list[Evento]`**
  - Apenas `status = 'published'` (R02), para a vitrine e para a API. Não calcula vagas.

- **`carregar_evento(conn, evento_id) -> Evento | None`**
  - `Evento` pelo id ou `None`.

- **`validar_entrada(*, nome, inicio, local, lotacao, preco_centavos, agora=None) -> None`** — aplica as
  regras de R01 e levanta `ErroDeValidacao`; chamada por `criar_evento` e `editar_evento` **antes** de
  qualquer escrita.

- **`linha_para_evento(linha) -> Evento`** — converte uma linha de `eventos` no `Evento`.

### Consome

- **`contas.guardas.exigir_organizador(request) -> Usuario`** — devolve o organizador da sessão;
  visitante é levado ao login, participante recebe recusa (F2, E01).
- **`contas.guardas.exigir_evento_do_organizador(conn, evento_id, organizador_id) -> Evento`** — devolve o
  evento só se for do organizador; caso contrário 404 sem corpo com dados (F2, E01).
- **`contas.servico.usuario_atual(request) -> Usuario | None`** — identidade atual, ou `None`.
- **`compra.inventario.vagas_ocupadas(conn, evento_id) -> int`** — pendentes + confirmados (F4, E02); usado
  por `editar_evento` para R03.

## Modelo de dados

- **`eventos`** (tabela própria da F1; colunas usadas):
  `id text pk`, `organizador_id text not null references usuarios(id)`, `nome text not null`,
  `inicio timestamptz not null`, `local text not null`, `lotacao integer not null`,
  `preco_centavos integer not null`, `status text not null default 'draft'`, `cancelado_em timestamptz`,
  `criado_em timestamptz`, `atualizado_em timestamptz`.
  `status` aceita só `draft`/`published`/`cancelled`.
- **Índices que importam:** `eventos(organizador_id)` (`eventos_organizador`; área de organizador e R13),
  `eventos(status)` (`eventos_status`; listagem pública). O `SELECT … FOR UPDATE` da compra (F4) trava a
  **linha** do evento, não o índice.
- Tabelas tocadas apenas por leitura: `usuarios` (dono) via `organizador_id`.

## Riscos e armadilhas

- **Validar só no formulário:** a edição passa sem validar `inicio` no futuro (quebra F1-C2).
- **Gravar status do formulário:** um evento pode nascer `published` e furar R02 (F1-C1).
- **`lotacao` como contador decrementado:** reintroduz a corrida de R07; lotação é dado do evento, as
  vagas ocupadas são **derivadas** (F4).
- **Comparar datas em fusos diferentes:** `inicio` "no futuro" avaliado em UTC mas interpretado em
  outro fuso aceita/rejeita a data errada.
- **Carregar o evento antes de autorizar:** vaza nome/números de evento de outro organizador (X01,
  F2-C3, F2-C4).
- **Calcular disponibilidade na listagem pública:** F1 passaria a depender de F4 na vitrine e duplicaria
  a conta de R05; a vitrine/API pedem a disponibilidade a F4.
- **Preço em ponto flutuante:** soma de receita diverge (F8-C2) e o valor gravado por compra perde
  exatidão (F4-C6).

## Regras do brief cobertas

R01 (campos, futuro na criação e edição), R02 (nasce rascunho; só publicado e não cancelado aparece),
R03 (lotação nunca abaixo das ocupadas; preço vale só para compras posteriores — a parte do preço é
garantida por F4 gravar `preco_centavos` na compra), R04 (página de gestão de URL própria).
