# ADR 0001 — Stack: Python, Postgres e HTML no servidor, tudo em Docker

## Contexto

A máquina do avaliador tem Linux ou macOS, Docker, Git e Node.js LTS — e nada além
disso. Qualquer runtime que não seja Node tem de rodar em container. O produto tem
uma regra (R07) que só se cumpre com controle transacional sério sob concorrência, e
três telas pequenas que nenhum critério avalia em termos de design.

## Opções consideradas

1. **Node.js puro, sem container.** Aproveitaria o único runtime garantido na máquina
   do avaliador. Custa: nada de transação com trava de linha explícita no driver
   padrão sem ORM, e amarraria o produto à versão de Node instalada.
2. **Python + FastAPI + SQLAlchemy.** O ORM resolve o mapeamento, mas esconde
   exatamente o que R07 exige enxergar: em que transação a linha do evento é travada.
3. **Python + FastAPI + SQL explícito com psycopg + Postgres.** O `SELECT … FOR UPDATE`
   fica visível no código que toma a decisão (ADR 0002), e o Postgres é quem garante a
   serialização.
4. **SPA (React/Next) separado do backend.** Seria mais código, mais um build e mais um
   processo para o avaliador subir, sem nenhum critério que o justifique.

## Decisão

**Python 3.12 + FastAPI**, com **Postgres 17** e **Jinja2 renderizando HTML no
servidor**, tudo em containers do `docker compose`, subindo com um comando. O acesso ao
banco é **SQL explícito com psycopg 3** — sem ORM — porque a regra que derrubou a
primeira tentativa do produto (R07) é uma regra sobre transação, e transação é uma
coisa que se escreve, não que se configura. O front-end é HTML + um CSS pequeno; o
produto e a API de parceiros são o mesmo processo, e a API vive sob `/api/partner`.

## Consequências

- A máquina do avaliador só precisa de **Docker**; o runtime Python vive na imagem.
- A vitrine, a página de gestão e a API de parceiros estão em um processo só, o que
  simplifica `$WEB` e `$API` (`localhost:8000` e `localhost:8000/api/partner`).
- **O código roda do checkout montado no container** (`./app:/srv/app:ro`); a imagem
  carrega apenas as dependências. Em troca de um `COPY` a mais no Dockerfile, o
  rebuild de uma onda paralela em worktree custa segundos.
- Não há ORM: toda consulta é escrita à mão. Em troca, o custo é visível — e nenhum
  comportamento de R05/R07/R12 depende do que um ORM decidiu esconder.
- Sem separação de front-end: se algum critério passasse a avaliar design, seria
  preciso refazer essa decisão.
