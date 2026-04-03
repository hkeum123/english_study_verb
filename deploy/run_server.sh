#!/bin/bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_SUPPORT_DIR="${HOME}/Library/Application Support/english-study"
DB_PATH_DEFAULT="${APP_SUPPORT_DIR}/sentences.db"

mkdir -p "${APP_SUPPORT_DIR}"

cd "${REPO_ROOT}/backend"

if [ ! -x ".venv/bin/uvicorn" ]; then
  echo "Missing backend/.venv. Run deploy/bootstrap_mac.sh or deploy via git first." >&2
  exit 1
fi

source .venv/bin/activate

export DB_PATH="${DB_PATH:-$DB_PATH_DEFAULT}"

exec .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
