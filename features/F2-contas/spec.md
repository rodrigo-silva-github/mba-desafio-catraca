# Spec — F2 Contas, sessão e escopo de acesso

## Escopo desta spec

Esta spec decide **como** o produto identifica pessoas e recorta o acesso: o formato da conta de
participante (nome, e-mail, senha), como a senha é guardada, como a sessão é persistida entre
requisições, e como as três guardas de autorização (`exigir_participante`, `exigir_organizador`,
`exigir_evento_do_organizador`) recortam o acesso por papel e por dono (R13). É a base de identidade de
todo o sistema — não consome nada. Não decide o que cada tela protegida faz (isso é das features que as
expõem), apenas quem pode entrar e o que acontece com quem não pode.

## Decisões técnicas

1. **Sessão persistida numa tabela `sessoes` com um cookie opaco `catraca_sessao`.** O cookie carrega só
   o token da sessão (gerado por `dominio.identificadores.novo_token_de_sessao()`), `HttpOnly`,
   `SameSite=Lax`, `Path=/`; a validade fica na tabela
   (`expira_em`, 7 dias). Por que: as dependências do `app/requirements.txt` não incluem `itsdangerous`/
   framework de sessão; um cookie que carrega apenas um token opaco não precisa de assinatura.
   Alternativa descartada: cookie assinado (`itsdangerous`/`starlette.SessionMiddleware`) — dependência
   nova sem regra que a exija.

2. **Senha com `hashlib.pbkdf2_hmac('sha256', senha, salt, 240_000)`, salt aleatório por usuário
   (`secrets.token_hex(16)`)**, guardada como `pbkdf2_sha256$240000$sal$hash` (hex) em
   `usuarios.senha_hash`, por `dominio.senhas.gerar_hash`/`conferir`. A comparação usa
   `hmac.compare_digest`. Por
   que: stdlib, sem `bcrypt`/`passlib` nas dependências. Alternativa descartada: bcrypt via `passlib`
   (mais uma dependência para o avaliador instalar).

3. **O produto só cria conta de participante; organizador vem só da seed (F2-C5).**
   `criar_conta_participante` grava `papel='participante'` sempre, ignorando qualquer papel vindo da
   requisição. Não existe rota de cadastro de organizador. Alternativa descartada: campo de papel no
   formulário.

4. **E-mail único no banco (`usuarios_email_unico`, índice único sobre `lower(email)`).**
   `criar_conta_participante` levanta `ErroDeValidacao` ao violar a restrição; o formulário re-renderiza
   com a mensagem e status `400` (F2-C2).

5. **`autenticar` devolve `Usuario | None` sem distinguir "e-mail inexistente" de "senha errada".**
   Ambas retornam `None` e a rota de entrada re-renderiza o formulário com a mesma mensagem genérica
   (F2-C2). Alternativa descartada: mensagens distintas — vazariam a existência do e-mail.

6. **Papéis em `usuarios.papel` ∈ {`participante`, `organizador`}.** A seed cria os dois organizadores e o
   participante. Papel é dado do usuário, não da sessão. Alternativa descartada: tabela de papéis.

7. **`iniciar_sessao(conn, resposta, usuario) -> str` cria a sessão, grava o cookie HttpOnly na resposta
   e devolve o token.** Por que: concentrar o transporte HTTP (set-cookie) junto da criação da sessão,
   sem `Request` no corpo do serviço. `encerrar_sessao(conn, request, resposta) -> None` apaga a linha e
   limpa o cookie.

8. **`usuario_atual(request) -> Usuario | None`** lê o cookie, busca a sessão não expirada e devolve o
   `Usuario`. Sessão ausente/expirada → `None` (e a linha expirada é ignorada).

9. **A ordem das guardas é sempre "sessão primeiro, evento depois".** `exigir_organizador` decide o
   papel antes de qualquer leitura de evento; `exigir_evento_do_organizador(conn, evento_id, organizador_id)`
   só então carrega o evento (via `eventos.servico.carregar_evento`) e confere `evento.organizador_id ==
   organizador_id`. Por que: R13/F2-C3/F2-C4 exigem não vazar nome nem números de evento de outro dono.
   Alternativa descartada: carregar o evento e checar o dono ao final.

10. **Respostas das guardas:** visitante (sem sessão) em área de organizador → `303` para `/entrar`;
    participante autenticado em área de organizador → `403` com página genérica, corpo **sem** dados de
    evento (F2-C4); evento de outro organizador → `404` sem corpo com dados do evento (F2-C3). Por que:
    R13; o `404` para "não é seu" não revela a existência do evento.

11. **`exigir_evento_do_organizador` é a dependência reutilizável de R13**, entregue por F2 para F1, F6,
    F7 e F8 (E01, E10, E14, E18). Por que: um único ponto de recorte evita que cada feature reimplemente
    a checagem de dono. Como ela chama `eventos.servico.carregar_evento` (F1), há uma leitura de F1→F2
    dentro da onda 1 (ambas as interfaces estão congeladas no alicerce).

12. **IDs de usuário com prefixo `usr_`; a sessão é identificada por um token opaco** gerado por
    `dominio.identificadores.novo_token_de_sessao()` (sem prefixo `sess_`). Por que: legibilidade; o
    brief exige IDs string.

## Interfaces

Assinaturas congeladas na seção 9 do PRD. Comportamento de cada uma:

### Provê — `contas.servico`

- **`criar_conta_participante(conn, *, nome, email, senha) -> Usuario`**
  - Cria usuário `papel='participante'`, id com prefixo `usr_`, senha hasheada (decisão 2).
  - Erros: `ErroDeValidacao` se o e-mail já existe; `ErroDeValidacao` se nome vazio, e-mail malformado ou
    senha vazia. Nada é gravado ao levantar.

- **`autenticar(conn, *, email, senha) -> Usuario | None`**
  - Devolve o `Usuario` se e-mail existe **e** a senha confere; `None` em qualquer outro caso (sem
    distinguir os motivos).

- **`usuario_atual(request) -> Usuario | None`**
  - Identidade da requisição a partir do cookie de sessão, ou `None`. É a base das guardas e do estado
    de logado nas páginas.

- **`iniciar_sessao(conn, resposta, usuario) -> str`**
  - Cria a linha em `sessoes`, grava o cookie HttpOnly `catraca_sessao` na resposta e devolve o token
    (de `dominio.identificadores.novo_token_de_sessao()`).

- **`encerrar_sessao(conn, request, resposta) -> None`**
  - Apaga a sessão e limpa o cookie. É o logout; não falha se a sessão já não existir.

- **`email_valido(email: str | None) -> bool`**
  - Regra única de e-mail bem formado (a mesma que a API de parceiros usa em `buyerEmail`).

- **`expiracao_daqui_a(dias: int | None = None) -> datetime`**
  - Instante de expiração da sessão.

- **`linha_para_usuario(linha) -> Usuario`**
  - Converte uma linha de `usuarios` no `Usuario`.

### Provê — `contas.guardas`

- **`exigir_participante(request) -> Usuario`** — devolve o participante autenticado; sem sessão →
  redireciona para `/entrar`.
- **`exigir_organizador(request) -> Usuario`** — devolve o organizador autenticado; visitante →
  redireciona para `/entrar`; participante autenticado → `403` sem dados.
- **`exigir_evento_do_organizador(conn, evento_id, organizador_id) -> Evento`** — devolve o evento só se
  `evento.organizador_id == organizador_id`; id inexistente ou de outro organizador → `404` sem dados do
  evento (R13).
- **`usuario_da_sessao(request) -> Usuario | None`** — atalho para o usuário já carregado em
  `request.state.usuario` pelo middleware (ou `servico.usuario_atual`).

### Consome

Nada (é a base de identidade do sistema). Faz uma leitura de `eventos.servico.carregar_evento` (F1)
dentro de `exigir_evento_do_organizador`.

## Modelo de dados

- **`usuarios`**: `id text pk` (`usr_…`), `nome text not null`, `email text not null` (único por
  `lower(email)`), `senha_hash text not null`, `papel text not null` (`participante`/`organizador`),
  `criado_em timestamptz`.
- **`sessoes`**: `token text pk`, `usuario_id text not null references usuarios(id)`, `criada_em
  timestamptz`, `expira_em timestamptz not null`.
- **Índices que importam:** `usuarios_email_unico` (único sobre `lower(email)`; F2-C2); `sessoes(token)`
  (pk — o caminho quente: achar a sessão do cookie a cada requisição); `sessoes(expira_em)`
  (`sessoes_expira`) para limpeza.
- **`eventos` (leitura):** `organizador_id` — usado por `exigir_evento_do_organizador` (R13).

## Riscos e armadilhas

- **Guard aplicado depois de carregar o evento:** vaza nome/números antes do `404` (quebra F2-C3,
  F2-C4, X01).
- **Mesma mensagem para e-mail inexistente e senha errada não é o bastante** se o e-mail único vazar
  por 500 em vez de re-render com `400` — F2-C2 exige rejeição limpa.
- **Sessão sem `HttpOnly`/`SameSite`:** cookie exposto a JS; não há regra que o exija, mas é higiene.
- **`papel` vindo do formulário:** um visitante se cadastra como organizador (quebra F2-C5).
- **`exigir_evento_do_organizador` devolvendo 403 com o nome do evento no corpo:** vaza dado de outro
  dono (quebra X01/X10/X14/X18).
- **Comparar senha com `==`:** timing attack; usar `hmac.compare_digest` (é o que `dominio.senhas` faz).
- **Sessão não expira:** cookie eterno.

## Regras do brief cobertas

R13 (cada organizador só vê e opera os próprios eventos, inclusive pela URL direta; participante e
visitante não acessam a área de organizador) e o cadastro de participante do brief (nome, e-mail e
senha; entrar e sair).
