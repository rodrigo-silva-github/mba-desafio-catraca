#!/usr/bin/env bash
#
# Roda os gates do projeto: lint e a suíte de testes automatizados, que inclui o
# teste de concorrência de R07 e os contratos de cada feature.
#
# Os gates sobem um ambiente PRÓPRIO e isolado (nome de projeto, portas e volumes
# separados) com o gateway simulado em modo rápido, para não atropelar o ambiente
# normal que o avaliador estiver usando. O modo rápido muda só o atraso do gateway,
# nunca o veredicto — o modo padrão continua sendo o do brief.
#
# O ambiente dos gates é sempre derrubado no fim, inclusive em caso de falha: a
# entrega exige que, depois de derrubar, nenhum container do projeto continue vivo.
#
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

export COMPOSE_PROJECT_NAME="${GATES_PROJETO:-catraca-gates}"
export WEB_PORT="${GATES_WEB_PORT:-8137}"
export GATEWAY_PORTA="${GATES_GATEWAY_PORTA:-8138}"
export DB_PORT="${GATES_DB_PORT:-5434}"
export GATEWAY_SPEED="${GATES_GATEWAY_SPEED:-rapido}"

encerrar() {
  local codigo=$?
  docker compose --profile testes down -v --remove-orphans --timeout 10 >/dev/null 2>&1 || true
  exit "${codigo}"
}
trap encerrar EXIT

echo "==> Gates: subindo ambiente isolado (${COMPOSE_PROJECT_NAME}, produto em :${WEB_PORT})"
docker compose up -d --build --wait

echo "==> Gates: lint (ruff)"
docker compose --profile testes run --rm --no-deps testes ruff check /srv/app/catraca

echo "==> Gates: testes automatizados (pytest)"
docker compose --profile testes run --rm --no-deps testes \
  pytest -q -p no:cacheprovider /testes

echo "==> Gates: passou"
