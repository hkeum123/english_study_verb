#!/bin/bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPLOY_ROOT="${HOME}/deploy"
BARE_REPO="${DEPLOY_ROOT}/english-study.git"
APP_DIR="${HOME}/apps/english-study"
LAUNCHD_DIR="${HOME}/Library/LaunchAgents"
PLIST_NAME="com.irene.english-study.plist"
PLIST_TARGET="${LAUNCHD_DIR}/${PLIST_NAME}"

mkdir -p "${DEPLOY_ROOT}" "${HOME}/apps" "${LAUNCHD_DIR}" "${HOME}/Library/Logs"

if [ ! -d "${BARE_REPO}" ]; then
  git init --bare "${BARE_REPO}"
fi

if ! git --git-dir="${BARE_REPO}" rev-parse --verify main >/dev/null 2>&1; then
  git --git-dir="${BARE_REPO}" fetch "${REPO_ROOT}" main:main
fi

if [ ! -f "${BARE_REPO}/hooks/post-receive" ]; then
  cp "${REPO_ROOT}/deploy/post-receive.example" "${BARE_REPO}/hooks/post-receive"
  chmod +x "${BARE_REPO}/hooks/post-receive"
fi

mkdir -p "${APP_DIR}"
git --work-tree="${APP_DIR}" --git-dir="${BARE_REPO}" checkout -f main
git --work-tree="${APP_DIR}" --git-dir="${BARE_REPO}" clean -fd -e backend/.venv/

cd "${APP_DIR}/backend"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

cp "${REPO_ROOT}/deploy/com.irene.english-study.plist" "${PLIST_TARGET}"

launchctl unload "${PLIST_TARGET}" >/dev/null 2>&1 || true
launchctl load "${PLIST_TARGET}"

cat <<EOF
Bootstrap complete.

1. Add this remote on your development machine:
   git remote add macmini ssh://<macmini>/Users/irene/deploy/english-study.git

2. Deploy with:
   git push macmini main

3. Check service status:
   curl http://127.0.0.1:8000/healthz
EOF
