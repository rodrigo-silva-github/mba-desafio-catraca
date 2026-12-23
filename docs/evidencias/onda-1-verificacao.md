# Onda 1 — evidências cruas

Data: 2026-12-23 · commit avaliado no momento da coleta: `a9e0a26` (merge da PR #4)

Registro sem edição do que foi executado e do que voltou. Nada aqui é resumo: é a saída
do comando.

## 1. A onda foi provadamente paralela

Os três PRs da onda 1 têm commits entrelaçados no tempo. A prova pedida pelo brief é que
o primeiro commit de cada PR seja anterior ao último commit dos outros:

```
$ git log --format='%h %ad %s' --date=iso main..feat/F1-eventos
9fdb122 2026-12-23 20:46:06 +0000 test(F1): cobre ordenacao das listagens, campos ausentes e evento cancelado
4645353 2026-12-23 20:45:48 +0000 feat(F1): resumo do evento na pagina de gestao (R04)
4bb1e3a 2026-12-23 20:45:00 +0000 feat(F1): testes de R01/R02/R03 e do fluxo HTTP (integra na onda 1)
2769902 2026-12-23 20:42:48 +0000 feat(F1): valida R01 e cria/edita/publica o evento (serviço e rotas)

$ git log --format='%h %ad %s' --date=iso main..feat/F2-contas
429468a 2026-12-23 20:44:35 +0000 test(F2): cobre cadastro, sessão e escopo de acesso (R13)
bd74d0b 2026-12-23 20:44:35 +0000 feat(F2): ajusta telas de entrar, criar conta e 403
2e34e59 2026-12-23 20:41:29 +0000 feat(F2): implementa cadastro, sessão e guardas de acesso

$ git log --format='%h %ad %s' --date=iso main..feat/F3-pagamentos
055d945 2026-12-23 20:46:23 +0000 test(F3): deixar os testes integra autocontidos e pular sem a onda
0e24837 2026-12-23 20:43:32 +0000 test(F3): cobrir decisão, atraso, cartão, callback e idempotência
01d348d 2026-12-23 20:43:31 +0000 feat(F3): aplicar resultado do gateway ao ingresso, idempotente
1654db4 2026-12-23 20:43:31 +0000 feat(F3): validar cartão e solicitar cobrança sem bloquear a compra
018c768 2026-12-23 20:43:31 +0000 feat(F3): gateway aceita cobrança, responde 202 e agenda o callback
1eec272 2026-12-23 20:43:01 +0000 feat(F3): decidir pelo final do cartão no gateway simulado
```

| PR | primeiro commit | último commit |
|---|---|---|
| #2 (F2) | 20:41:29 | 20:44:35 |
| #1 (F1) | 20:42:48 | 20:46:06 |
| #3 (F3) | 20:43:01 | 20:46:23 |

Cada primeiro é anterior a cada um dos outros dois últimos. As três features correram ao
mesmo tempo, em worktrees separados, com projetos de compose, portas e volumes próprios:

```
$ git worktree list
/home/user/workspace/mba-desafio-catraca            a9e0a26 [main]
/home/user/workspace/mba-desafio-catraca/.worktrees/F1-eventos      9fdb122 [feat/F1-eventos]
/home/user/workspace/mba-desafio-catraca/.worktrees/F2-contas       429468a [feat/F2-contas]
/home/user/workspace/mba-desafio-catraca/.worktrees/F3-pagamentos  055d945 [feat/F3-pagamentos]
```

## 2. Os PRs

```
$ gh pr list --state all
#3 feat/F3-pagamentos [MERGED] feat(F3): Pagamentos — gateway simulado e resposta assíncrona
#2 feat/F2-contas     [MERGED] feat(F2): Contas, sessão e escopo de acesso (R13)
#1 feat/F1-eventos    [MERGED] feat(F1): Eventos — criação, edição e publicação
#4 fix/alicerce-e-onda-1 [MERGED] fix(alicerce): status HTTP correto nas páginas de erro e limpeza pós-onda 1
```

## 3. O defeito de alicerce que a onda 1 revelou, e a correção

Antes (o corpo estava certo, o status não):

```
$ curl -s -b cookies -o /dev/null -w '%{http_code}' http://localhost:8000/organizador/eventos
200
```

Depois da PR #4:

```
$ curl -s -o /dev/null -w 'HTTP %{http_code} -> %{redirect_url}\n' http://localhost:8000/organizador/eventos
HTTP 303 -> http://localhost:8000/entrar?erro=Entre+para+continuar

$ curl -s -c cj.txt -o /dev/null -w 'login HTTP %{http_code}\n' \
    -X POST -d 'email=paula.participante@catraca.dev&senha=***' http://localhost:8000/entrar
login HTTP 303
$ curl -s -b cj.txt -o /tmp/p403.html -w 'HTTP %{http_code}\n' http://localhost:8000/organizador/eventos
HTTP 403
$ grep -o '<h1>[^<]*</h1>' /tmp/p403.html
<h1>Acesso negado</h1>

$ curl -s -b cj2.txt -o /tmp/p404.html -w 'HTTP %{http_code}\n' http://localhost:8000/organizador/eventos/evt_naoexiste
HTTP 404
$ grep -o '<h1>[^<]*</h1>' /tmp/p404.html
<h1>Não encontrado</h1>
```

O organizador B abrindo o evento do organizador A responde a **mesma** página 404, sem
nome, sem números e sem ingressos: é o R13 verificado pelo status e pelo corpo.

## 4. A suíte depois da onda 1 e da PR de alicerce

```
$ docker compose --profile testes run --rm testes pytest -q /testes
6 failed, 71 passed, 3 skipped in 9.05s
```

As seis falhas são todas de dependência declarada e ainda não implementada:

```
FAILED test_ambiente.py::test_a_api_de_parceiros_recusa_sem_chave            -> espera F5 (onda 3)
FAILED test_f1_eventos.py::test_f1_c4_publicado_aparece_na_api_de_parceiros  -> espera F5 (onda 3)
FAILED test_f2_contas.py::test_f2_c1_o_participante_passa_a_ver_meus_ingressos        -> espera F4 (onda 2)
FAILED test_f2_contas.py::test_f2_c4_organizador_nao_entra_na_area_do_participante    -> espera F4 (onda 2)
FAILED test_f2_contas.py::test_f2_c4_visitante_no_meus_ingressos_vai_para_o_login     -> espera F4 (onda 2)
FAILED test_f2_contas.py::test_x03_ingresso_aparece_so_para_o_comprador               -> espera F4 (onda 2)
```

Nenhuma é regressão: são exatamente as arestas do grafo do PRD apontando para o que
ainda não chegou.

## 5. A tabela do gateway no modo padrão (F3)

O `202` do gateway devolve `atraso_ms`, então a tabela do brief foi conferida sem
esperar 40 s. Leituras no modo `normal`:

| final do cartão | atraso lido | faixa do brief |
|---|---|---|
| `0001` | 3524 ms | 2 s a 5 s |
| `0002` | 2712 ms | 2 s a 5 s |
| `0003` | 33959 ms | 30 s a 40 s |
| `0004` | 36633 ms | 30 s a 40 s |
| `0009` | 4806 ms | 2 s a 5 s |
