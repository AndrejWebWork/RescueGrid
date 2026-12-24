#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root/backend"
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8017 &
api_pid=$!
cd "$root/frontend"
npm run dev &
web_pid=$!
trap 'kill $api_pid $web_pid' INT TERM EXIT
wait
