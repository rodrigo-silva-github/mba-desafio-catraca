# Onda 2 (F4) — evidências cruas

Data: 2026-12-23 · commit avaliado no momento da coleta: `4775ae6` (merge da PR #5)

## 1. A suíte na main depois da onda 2

```
$ docker compose --profile testes run --rm testes pytest -q /testes
2 failed, 87 passed, 7 skipped in 23.17s
```

As duas falhas são as duas rotas da **API de parceiros**, que ainda é esqueleto (F5,
onda 3):

```
FAILED test_ambiente.py::test_a_api_de_parceiros_recusa_sem_chave
FAILED test_f1_eventos.py::test_f1_c4_publicado_aparece_na_api_de_parceiros
```

Os 7 `skipped` são os `integra` das features que ainda não chegaram:

```
SKIPPED test_f3_pagamentos.py — 3 itens (X04, X05, X13): compram pela API de parceiros
SKIPPED test_f4_vagas_e_compra.py:64 — depende de F5 (API de parceiros): HTTP 501
SKIPPED test_f4_vagas_e_compra.py:64 — depende de F6 (check-in): HTTP 501
SKIPPED test_f4_vagas_e_compra.py:64 — depende de F7 (cancelamento): HTTP 501
SKIPPED test_f4_vagas_e_compra.py:493 — depende de F8 (painel)
```

## 2. A rajada de R07, três rodadas

O passo 15 do brief: 30 compras simultâneas para 5 vagas, em eventos novos a cada
rodada. Duas passagens na main, mais três rodadas só da rajada:

```
$ pytest -q /testes/test_concorrencia.py
1 passed in 8.25s
1 passed in 5.84s
1 passed in 3.58s
```

O teste afirma, para cada rodada: exatamente 5 ingressos criados no banco naquele
evento, 25 recusas, nenhuma resposta 5xx. Ele roda pela porta da rua — `POST
/eventos/{id}/compras`, com 30 threads de verdade — e não pela camada de serviço.

## 3. Os testes de F2 que esperavam a rota de compra

Estavam vermelhos na main desde a onda 1, porque `/meus-ingressos` e
`/eventos/{id}/compras` eram esqueleto. Ficaram verdes com a F4, **sem que nenhum dos
quatro arquivos de teste fosse editado**:

```
test_f2_contas.py::test_f2_c1_o_participante_passa_a_ver_meus_ingressos
test_f2_contas.py::test_f2_c4_organizador_nao_entra_na_area_do_participante
test_f2_contas.py::test_f2_c4_visitante_no_meus_ingressos_vai_para_o_login
test_f2_contas.py::test_x03_ingresso_aparece_so_para_o_comprador
```

## 4. A compra e a recusa, pelo HTTP

```
1ª compra   -> 303 para /meus-ingressos?recado=...
             banco: status=pending, length(codigo)=8, preco_centavos=1000, canal=web
2ª compra   -> 409  (com "Ingressos esgotados" na vitrine, nada gravado)
cartão 123  -> 400  (recusado antes de criar ingresso)
```
