#!/usr/bin/env bash
#
# Derruba tudo o que a subida iniciou: nenhuma porta do produto responde e nenhum
# container do projeto continua rodando.
#
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

: "${COMPOSE_PROJECT_NAME:=catraca}"

echo "==> Catraca: derrubando"
docker compose --profile testes down -v --remove-orphans --timeout 10

# Rede de segurança: qualquer container que ainda carregue o rótulo do projeto.
sobrou="$(docker ps -aq --filter "label=com.docker.compose.project=${COMPOSE_PROJECT_NAME}")"
if [ -n "${sobrou}" ]; then
  echo "==> Encerrando containers remanescentes do projeto ${COMPOSE_PROJECT_NAME}"
  # shellcheck disable=SC2086
  docker rm -f ${sobrou} >/dev/null
fi

cat <<FIM

==> Derrubado.
    containers do projeto ${COMPOSE_PROJECT_NAME}: $(docker ps -aq --filter "label=com.docker.compose.project=${COMPOSE_PROJECT_NAME}" | wc -l)
    portas do produto respondendo: $( (command -v curl >/dev/null && curl -s -o /dev/null -m 2 -w '%{http_code}' "http://localhost:${WEB_PORT:-8000}/saude") || echo '000')

FIM
