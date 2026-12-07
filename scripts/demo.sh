#!/usr/bin/env bash
# Tarefas da demonstracao Conform.IA para Git Bash e WSL (equivalente a scripts/demo.ps1).
# Opera somente o projeto Compose "conformia-demo" e nunca remove volumes (down sem -v).
#
# Uso, a partir de qualquer pasta:
#   bash scripts/demo.sh <prepare|samples|up|check|smoke|logs|ps|down>
set -euo pipefail

cd "$(dirname "$0")/.."

COMPOSE=(docker compose --env-file .env -p conformia-demo
  -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml)

python_run() {
  if command -v uv >/dev/null 2>&1; then
    uv run --frozen python "$@"
  elif command -v python3 >/dev/null 2>&1; then
    python3 "$@"
  elif command -v python >/dev/null 2>&1; then
    python "$@"
  else
    echo "Python nao encontrado: instale uv ou Python 3.11 ou superior." >&2
    exit 1
  fi
}

task_prepare() {
  python_run scripts/demo_env.py
  python_run backend/scripts/smoke_test.py --setup-env .env
}

case "${1:-}" in
  prepare)
    task_prepare
    ;;
  samples)
    python_run backend/scripts/generate_demo_samples.py --relative-only
    ;;
  up)
    task_prepare
    "${COMPOSE[@]}" up -d --build --wait --wait-timeout 300
    echo "Frontend:  http://localhost:5173"
    echo "API docs:  http://localhost:8000/docs"
    echo "Preflight: bash scripts/demo.sh check"
    ;;
  check)
    python_run scripts/demo_preflight.py
    ;;
  smoke)
    "${COMPOSE[@]}" exec -T backend python scripts/smoke_test.py
    ;;
  logs)
    "${COMPOSE[@]}" logs -f --tail 200
    ;;
  ps)
    "${COMPOSE[@]}" ps
    ;;
  down)
    "${COMPOSE[@]}" down --remove-orphans
    ;;
  *)
    echo "Uso: bash scripts/demo.sh <prepare|samples|up|check|smoke|logs|ps|down>" >&2
    exit 2
    ;;
esac
