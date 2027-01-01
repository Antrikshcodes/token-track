#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Setting up TokenTrack backend..."
cd "$ROOT_DIR/backend"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e '.[dev]'
.venv/bin/pip install -e ../sdk
.venv/bin/alembic upgrade head

echo "==> Setting up TokenTrack frontend..."
cd "$ROOT_DIR/frontend"
npm install

echo "==> Setup complete! Run ./scripts/dev.sh to start TokenTrack."
