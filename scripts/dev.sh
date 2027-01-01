#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cleanup() {
  echo ""
  echo "Stopping TokenTrack services..."
  kill "${API_PID:-}" "${UI_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd "$ROOT_DIR/backend"
.venv/bin/alembic upgrade head
.venv/bin/uvicorn tokentrack.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

cd "$ROOT_DIR/frontend"
npm run dev &
UI_PID=$!

echo "TokenTrack API:       http://127.0.0.1:8000"
echo "TokenTrack Dashboard: http://localhost:3000"
wait
