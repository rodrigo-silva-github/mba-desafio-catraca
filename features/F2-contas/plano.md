# Plano — F2 Contas, sessão e escopo

## Pré-requisitos

- **Alicerce na `main`:** dataclasses `Usuario`/`Evento` (`catraca.dominio.modelos`), gerador de token de
  sessão em `catraca.dominio.identificadores`, hash de senha em `catraca.dominio.senhas` e a conexão
  `catraca.db.conexao()`. A tabela `usuarios` existe (a seed grava os dois organizadores e o
  participante).
- **F1 (mesma onda, paralela):** `eventos.servico.carregar_evento`, usada só por
  `exigir_evento_do_organizador`. Sem F1, a guarda de escopo pode esperar; `exigir_participante` e
  `exigir_organizador` (porteiro de papel) já fecham sem F1.
- **F4 (onda 2, posterior):** a rota `/meus-ingressos` é de F4 (`compra.rotas`); F2 provê só a guarda
  `exigir_participante` que ela usa.
- **Ambiente:** `./scripts/up.sh` sobe produto + banco com a seed; `$WEB=http://localhost:8000`; as
  credenciais dos organizadores A/B e do participante estão no README.

## Etapas

1. **Criar `usuarios` e `sessoes` e ajustar a seed.**
   - O que fazer: colunas de `usuarios` (`id,nome,email,senha_hash,papel,criado_em`) e `sessoes`
     (`token,usuario_id,criada_em,expira_em`); índice `usuarios_email_unico` único sobre `lower(email)`; a
     seed cria organizador A, B e o participante, idempotente ao rodar de novo.
   - Arquivos tocados: `app/catraca/migracoes/0001_inicial.sql`, `app/catraca/seed.py`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select email,papel from usuarios order by papel,email;"
     ```

2. **Implementar `criar_conta_participante` e o formulário.**
   - O que fazer: `GET/POST /criar-conta` (campos `nome,email,senha`), sempre `papel='participante'`; em
     sucesso inicia a sessão e redireciona para `/meus-ingressos`; e-mail repetido re-renderiza com `400`.
   - Arquivos tocados: `app/catraca/features/contas/servico.py`, `app/catraca/features/contas/rotas.py`,
     `app/catraca/templates/criar_conta.html`.
   - Comando que comprova:
     ```
     curl -s -c /tmp/catraca-f2-part.txt -X POST "$WEB/criar-conta" \
       --data-urlencode 'nome=Ana' --data-urlencode 'email=ana@example.com' --data-urlencode 'senha=trocar123' \
       -o /dev/null -w '%{http_code}\n'          # 303
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select email,papel from usuarios where email='ana@example.com';"   # participante
     ```

3. **Implementar `autenticar`, `iniciar_sessao`, `encerrar_sessao` e as rotas de sessão.**
   - O que fazer: `GET/POST /entrar` (login; senha errada re-renderiza o formulário com a mensagem
     genérica), `POST /sair` (apaga a sessão e o cookie).
   - Arquivos tocados: `app/catraca/features/contas/servico.py`, `app/catraca/features/contas/rotas.py`,
     `app/catraca/templates/entrar.html`.
   - Comando que comprova:
     ```
     curl -s -c /tmp/catraca-f2-demo.txt -X POST "$WEB/entrar" \
       --data-urlencode "email=$PART_EMAIL" --data-urlencode 'senha=errada' -o /dev/null -w '%{http_code}\n'  # 200 (re-render, sem sessão)
     curl -s -c /tmp/catraca-f2-demo.txt -X POST "$WEB/entrar" \
       --data-urlencode "email=$PART_EMAIL" --data-urlencode "senha=$PART_SENHA" -o /dev/null -w '%{http_code}\n'  # 303
     ```

4. **Implementar `usuario_atual` e as guardas de papel `exigir_participante`/`exigir_organizador`.**
   - O que fazer: leitura do cookie → sessão → usuário; participante sem sessão → `303 /entrar`;
     participante autenticado em rota de organizador → `403` sem dados.
   - Arquivos tocados: `app/catraca/features/contas/servico.py`, `app/catraca/features/contas/guardas.py`.
   - Comando que comprova:
     ```
     curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "$WEB/organizador/eventos"      # 303 /entrar (visitante)
     curl -s -b /tmp/catraca-f2-orgA.txt "$WEB/organizador/eventos" -o /dev/null -w '%{http_code}\n'      # 200 (organizador)
     ```

5. **Implementar `exigir_evento_do_organizador` (R13 reutilizável).**
   - O que fazer: carrega o evento por `carregar_evento`, confere `organizador_id == organizador_id`,
     senão `404` sem dados. A rota `/meus-ingressos` (F4) usa `exigir_participante`.
   - Arquivos tocados: `app/catraca/features/contas/guardas.py`, `app/catraca/features/contas/servico.py`.
   - Comando que comprova:
     ```
     curl -s -b /tmp/catraca-f2-orgA.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'      # 200 (dono)
     curl -s -b /tmp/catraca-f2-orgB.txt "$WEB/organizador/eventos/$E1" -o /dev/null -w '%{http_code}\n'      # 404 (não dono)
     ```

6. **Escrever os testes e rodar o gate.**
   - O que fazer: `tests/test_f2_contas.py` cobrindo cadastro/login (F2-C1, F2-C2), escopo por organizador
     (F2-C3, F2-C4), ausência de cadastro de organizador (F2-C5).
   - Arquivos tocados: `tests/test_f2_contas.py`.
   - Comando que comprova:
     ```
     docker compose --profile testes run --rm testes pytest -q /testes/test_f2_contas.py && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] Visitante cria conta (nome, e-mail, senha) e passa a ver "Meus ingressos" (F2-C1).
- [ ] E-mail repetido é rejeitado (`400`); senha errada não autentica (F2-C2).
- [ ] Organizador da seed entra e só vê os eventos dele, inclusive pela URL direta (F2-C3).
- [ ] Visitante é levado ao login e participante recebe recusa sem dado de evento no corpo (F2-C4).
- [ ] Não existe rota de cadastro de organizador (F2-C5).
- [ ] `exigir_evento_do_organizador` é a única implementação do recorte de R13, reusada por F1/F6/F7/F8.
- [ ] `docker compose --profile testes run --rm testes pytest -q /testes/test_f2_contas.py` passa e
      `./scripts/gates.sh` passa na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra X01/X10/X14/X18:** se `exigir_evento_do_organizador` devolver `403` com dados do evento em
  vez de `404` limpo, a área de organizador vaza evento de outro dono (R13).
- **Quebra F2-C4:** se participante autenticado receber `200`/dados na área de organizador.
- **Quebra F5/F6/F7/F8:** todas consomem as guardas; mudar a assinatura de `exigir_organizador` (onda 1,
  congelada) força PR de alicerce.
- **Quebra o login do organizador da seed:** se `autenticar` só aceitar papel `participante`.
- **Quebra `/meus-ingressos` de F4:** se a rota deixar de usar `exigir_participante` (F4 pendura a
  listagem nela).
