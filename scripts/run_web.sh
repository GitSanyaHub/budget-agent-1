#!/usr/bin/env bash
# Новый веб-интерфейс: собирает фронтенд (web/) и запускает API + статику на одном порту.
#   scripts/run_web.sh                  → http://localhost:8600 на data/budget.sqlite
#   BUDGET_DB=demo/demo.sqlite scripts/run_web.sh   → на демо-истории
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"
[ -d web/node_modules ] || (cd web && npm install)
(cd web && npm run build)
exec "$PY" -m uvicorn budget_agent.api:app --host 127.0.0.1 --port "${PORT:-8600}"
