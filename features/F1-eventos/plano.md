# Plano — F1 Eventos

## Pré-requisitos

- **Alicerce na `main`:** dataclasses `Evento`/`Usuario`/`Ingresso` (`dominio.modelos`), constantes
  `EVENTO_*`/`INGRESSO_*` (`dominio.estados`), `novo_evento_id()` (`dominio.identificadores`) e o
  helper de conexão `dominio.banco.conexao()`. A tabela `events` e a tabela `users` existem.
- **F2 (mesma onda, paralela):** para as rotas de gestão, `contas.guardas.exigir_organizador` e
  `exigir_evento_do_organizador`. Enquanto F2 não estiver mergeada, F1 pode subir com um stub que lê a
  sessão; a integração de verdade fecha na onda 1.
- **F4 (onda 2, posterior):** `compra.inventario.vagas_ocupadas` — necessária apenas para o ramo de R03
  em `editar_evento` (F1-C5) e para a disponibilidade na vitrine (F1 → F4 é E02).
- **Ambiente:** `./scripts/up.sh` sobe produto + banco + gateway com a seed; `$WEB=$API=http://localhost:8000`;
  credenciais do organizador e do participante da seed no README; `$KEY` = chave de parceiro.

## Etapas

1. **Criar a tabela `events` e o `Evento` (ou confirmar o que o alicerce já deixou).**
   - O que fazer: garantir colunas `id, name, starts_at, venue, capacity, price_cents, status,
     organizador_id, created_at, updated_at`; índices `events(organizador_id)`, `events(status)`.
   - Arquivos tocados: `app/dominio/modelos.py`, `app/dominio/esquema.sql` (ou migração da seed).
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c '\d events'
     ```

2. **Implementar `criar_evento` e `carregar_evento`.**
   - O que fazer: INSERT com `status='draft'` e validações de R01; `carregar_evento` devolve `None`
     para id inexistente. IDs `evt_…`.
   - Arquivos tocados: `app/eventos/servico.py`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select id,name,status,capacity,price_cents from events order by created_at desc limit 3;"
     ```

3. **Implementar `editar_evento` e `publicar_evento`.**
   - O que fazer: update mantendo status; recusar `lotacao` abaixo de `vagas_ocupadas` (chama F4) e
     evento cancelado; `publicar_evento` faz `draft → published` idempotente.
   - Arquivos tocados: `app/eventos/servico.py`.
   - Comando que comprova:
     ```
     docker compose exec -T db psql -U catraca -d catraca -c \
       "select id,status,capacity,price_cents from events where id='$E1';"
     ```

4. **Expor as rotas HTML de criação/edição/publicação e a página de gestão.**
   - O que fazer: `POST /eventos` (criar), `POST /eventos/{id}/editar`, `POST /eventos/{id}/publicar`,
     `GET /eventos/{id}/gestao` (página que hospeda todos os blocos, R04); cada rota de gestão passa
     por `exigir_organizador` + `exigir_evento_do_organizador` antes de ler o evento.
   - Arquivos tocados: `app/web/rotas_eventos.py`, `app/web/templates/gestao.html`,
     `app/web/templates/form_evento.html`.
   - Comando que comprova:
     ```
     curl -s -c /tmp/orgA.txt -b /tmp/orgA.txt -X POST "$WEB/sessao" \
       --data-urlencode "email=$ORG_A_EMAIL" --data-urlencode "senha=$ORG_A_SENHA" \
       -o /dev/null -w '%{http_code}\n'
     curl -s -b /tmp/orgA.txt "$WEB/eventos/$E1/gestao" -o /dev/null -w '%{http_code}\n'   # 200
     ```

5. **Implementar `listar_eventos_publicos` e `listar_eventos_do_organizador`.**
   - O que fazer: a pública filtra `status='published'`; a do organizador filtra por `organizador_id`.
   - Arquivos tocados: `app/eventos/servico.py`, `app/web/rotas_vitrine.py`, `app/web/rotas_org.py`.
   - Comando que comprova:
     ```
     curl -s "$WEB/" | grep -c 'Jazz no Porão'                                   # rascunho: 0
     curl -s -H "X-Api-Key: $KEY" "$API/api/partner/events" | jq 'length'
     ```

6. **Escrever os testes de F1 e rodar o gate.**
   - O que fazer: `tests/test_eventos.py` cobrindo R01 (futuro, lotação, preço), R02 (rascunho fora da
     listagem) e R04 (URL própria protegida).
   - Arquivos tocados: `tests/test_eventos.py`.
   - Comando que comprova:
     ```
     pytest tests/test_eventos.py -q && ./scripts/gates.sh
     ```

## Definition of Done desta feature

- [ ] Evento nasce `draft`; criar com nome/local, `inicio` futuro, `lotacao ≥ 1`, `preco > 0` grava e
      **não** aparece na vitrine nem em `GET /api/partner/events` (F1-C1).
- [ ] Criar/editar com `inicio` no passado é rejeitado sem gravar (F1-C2).
- [ ] Criar com `lotacao 0` ou `preco 0` é rejeitado (F1-C3).
- [ ] Publicar `draft` → `published` e o evento aparece na vitrine e na API (F1-C4).
- [ ] Reduzir `lotacao` abaixo das ocupadas é rejeitado; aumentar é aceito (F1-C5, onda 2 com F4).
- [ ] Mudar preço não altera compras já feitas; compras novas usam o preço novo (F1-C6, onda 2).
- [ ] Cada evento tem `GET /eventos/{id}/gestao` (R04) como a página que hospeda edição, publicação,
      cancelamento, check-in e painel (F1-C7).
- [ ] Nenhuma rota de gestão devolve dados de evento de outro organizador (X01).
- [ ] `pytest tests/test_eventos.py` passa e `./scripts/gates.sh` passa na branch.
- [ ] Contrato (`contrato.md`) executado item a item, com evidência arquivada.

## Riscos de integração

- **Quebra F4 (E02):** se `listar_eventos_publicos` devolver rascunho ou cancelado, a vitrine e a API
  mostram evento que não vende — quebra F5-C1, X06, X02.
- **Quebra R07/F4-C4:** se `editar_evento` mexer em contador de vagas em vez de só validar `capacity`.
- **Quebra F1-C5:** se `editar_evento` não consultar `vagas_ocupadas` ao reduzir lotação.
- **Quebra X01/R13:** se a autorização rodar depois de carregar o evento, vaza o evento de outro dono.
- **Quebra X15/X08:** se a página de gestão deixar de ser única (`/eventos/{id}/gestao`), o painel e o
  formulário de check-in perdem sua casa.
