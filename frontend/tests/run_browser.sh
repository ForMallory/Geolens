#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
mkdir -p .work
PY="${GEOLENS_PYTHON:-python}"
"$PY" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 > .work/frontend-backend.log 2>&1 &
bpid=$!
(cd frontend && npm run dev -- --port 5173 --strictPort > ../.work/frontend-vite.log 2>&1) &
vpid=$!
trap 'kill "$bpid" "$vpid" 2>/dev/null||true' EXIT
for i in $(seq 1 100); do if curl -sSf http://127.0.0.1:8000/api/v1/health >/dev/null && curl -sSf http://127.0.0.1:5173/ >/dev/null;then break;fi; sleep .3; done
"$PY" frontend/tests/browser_e2e.py
