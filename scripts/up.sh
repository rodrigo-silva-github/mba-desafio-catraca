#!/usr/bin/env bash
#
# Sobe o produto inteiro — banco, gateway de pagamento simulado e aplicação — a
# partir de um clone limpo, com a seed carregada, sem nenhum outro passo.
#
# Não exige arquivo .env: todos os valores têm padrão embutido no compose.yaml.
#
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

: "${WEB_PORT:=8000}"
: "${GATEWAY_PORTA:=8099}"

echo "==> Catraca: subindo (produto em http://localhost:${WEB_PORT})"
docker compose up -d --build --wait

# A seed roda na própria subida (CATRACA_SEMEAR=1, padrão do compose). Rodá-la de
# novo aqui é de propósito: se ela não for idempotente, a subida falha na hora, e
# não na mão do avaliador.
echo "==> Catraca: conferindo a seed (roda de novo, sem erro)"
docker compose exec -T app python -m catraca.seed

cat <<FIM

==> Pronto.
    produto ................. http://localhost:${WEB_PORT}
    API de parceiros ........ http://localhost:${WEB_PORT}/api/partner/events
    gateway simulado ........ http://localhost:${GATEWAY_PORTA}
    credenciais ............. ver a seção "Credenciais" do README.md

FIM
