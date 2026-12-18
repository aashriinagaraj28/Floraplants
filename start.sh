#!/bin/sh
set -e
cd "$(dirname "$0")"
if command -v npm >/dev/null; then (cd frontend && npm ci && npm run build) || echo "WARNING: frontend build failed"; else echo "WARNING: install Node.js to get the latest screens"; fi
cd backend
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python check_keys.py
echo "Open http://127.0.0.1:5000"
.venv/bin/python app.py
