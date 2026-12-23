#!/usr/bin/env bash
#
# Ambiente de uma onda paralela: um worktree por feature, na sua branch, com o seu
# próprio projeto de compose, portas e volumes.
#
#   ./scripts/ambiente-paralelo.sh subir    F1-eventos
#   ./scripts/ambiente-paralelo.sh status   F1-eventos
#   ./scripts/ambiente-paralelo.sh derrubar F1-eventos
#   ./scripts/ambiente-paralelo.sh lista
#
# É assim que as ondas 1, 3 e 4 foram implementadas: três features ao mesmo tempo,
# cada uma no seu diretório e na sua branch, sem uma atropelar o ambiente da outra.
# O código é montado do checkout (compose.yaml), então cada worktree sobe o SEU código
# reaproveitando as mesmas imagens — o rebuild custa segundos.
#
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${RAIZ}"

ACAO="${1:-}"
NOME="${2:-}"

uso() {
  echo "uso: $0 {subir|status|derrubar|lista} [nome-da-feature]" >&2
  exit 2
}

[ -n "${ACAO}" ] || uso

# Portas e projeto derivados do nome: o mesmo nome sempre cai no mesmo bloco, e
# nomes diferentes nunca colidem.
derivar() {
  local nome="$1"
  local semente
  semente="$(printf '%s' "${nome}" | cksum | cut -d' ' -f1)"
  local bloco=$(( (semente % 700) + 100 ))   # 100..799
  PROJETO="catraca-$(printf '%s' "${nome}" | tr '[:upper:]' '[:lower:]')"
  WEB_PORT=$(( 8100 + bloco ))
  GATEWAY_PORTA=$(( 9100 + bloco ))
  DB_PORT=$(( 5500 + bloco ))
  export PROJETO WEB_PORT GATEWAY_PORTA DB_PORT
}

DIRETORIO="${RAIZ}/.worktrees/${NOME}"

case "${ACAO}" in
  lista)
    git worktree list
    echo
    docker ps --format '{{.Names}}\t{{.Ports}}' --filter "label=com.docker.compose.project=catraca-f1-eventos" \
                                    --filter "label=com.docker.compose.project=catraca-f2-contas" \
                                    --filter "label=com.docker.compose.project=catraca-f3-pagamentos" \
                                    --filter "label=com.docker.compose.project=catraca-f5-api-parceiros" \
                                    --filter "label=com.docker.compose.project=catraca-f6-checkin" \
                                    --filter "label=com.docker.compose.project=catraca-f7-cancelamento" \
                                    --filter "label=com.docker.compose.project=catraca-f8-painel"
    ;;

  subir)
    [ -n "${NOME}" ] || uso
    derivar "${NOME}"
    if [ ! -d "${DIRETORIO}" ]; then
      echo "==> criando worktree ${DIRETORIO} na branch feat/${NOME} (a partir da main)"
      git worktree add "${DIRETORIO}" -b "feat/${NOME}" main
    fi
    echo "==> subindo ${PROJETO} (produto em http://localhost:${WEB_PORT})"
    cd "${DIRETORIO}"
    COMPOSE_PROJECT_NAME="${PROJETO}" WEB_PORT="${WEB_PORT}" \
      GATEWAY_PORTA="${GATEWAY_PORTA}" DB_PORT="${DB_PORT}" \
      docker compose up -d --build --wait
    echo "==> pronto: http://localhost:${WEB_PORT}"
    ;;

  status)
    [ -n "${NOME}" ] || uso
    derivar "${NOME}"
    cd "${DIRETORIO}"
    COMPOSE_PROJECT_NAME="${PROJETO}" docker compose ps
    ;;

  derrubar)
    [ -n "${NOME}" ] || uso
    derivar "${NOME}"
    cd "${DIRETORIO}"
    COMPOSE_PROJECT_NAME="${PROJETO}" docker compose --profile testes down -v --remove-orphans
    sogros="$(docker ps -aq --filter "label=com.docker.compose.project=${PROJETO}")"
    [ -z "${sogros}" ] || docker rm -f ${sogros} >/dev/null
    echo "==> ${PROJETO} derrubado"
    ;;

  *)
    uso
    ;;
esac
