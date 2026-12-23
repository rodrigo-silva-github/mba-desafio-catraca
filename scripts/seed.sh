#!/usr/bin/env bash
#
# Carrega a seed (dois organizadores e um participante no modo padrão).
# É idempotente: pode rodar quantas vezes quiser, sem erro e sem duplicar nada.
#
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

docker compose exec -T app python -m catraca.seed "$@"
