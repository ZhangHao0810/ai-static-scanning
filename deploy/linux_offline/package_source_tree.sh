#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
REPO_NAME="$(basename "${REPO_ROOT}")"
PARENT_DIR="$(cd "${REPO_ROOT}/.." && pwd)"
DATE_TAG="$(date +%Y%m%d-%H%M%S)"
OUTPUT_NAME="${REPO_NAME}-src-${DATE_TAG}.tar.gz"
OUTPUT_PATH="${PARENT_DIR}/${OUTPUT_NAME}"
PRELOADED_ASSETS_DIR="${REPO_ROOT}/deploy/linux_offline/preloaded_runtime_assets"

echo "[pack] repo      = ${REPO_ROOT}"
echo "[pack] output    = ${OUTPUT_PATH}"
if [[ -d "${PRELOADED_ASSETS_DIR}" ]] && find "${PRELOADED_ASSETS_DIR}" -mindepth 1 -print -quit >/dev/null 2>&1; then
    echo "[pack] preload   = include ${PRELOADED_ASSETS_DIR}"
else
    echo "[pack] preload   = not found or empty: ${PRELOADED_ASSETS_DIR}"
fi

cd "${PARENT_DIR}"

tar \
  --exclude="${REPO_NAME}/.git" \
  --exclude="${REPO_NAME}/.codex" \
  --exclude="${REPO_NAME}/.venv" \
  --exclude="${REPO_NAME}/.venv/*" \
  --exclude="${REPO_NAME}/venv" \
  --exclude="${REPO_NAME}/venv/*" \
  --exclude="${REPO_NAME}/env" \
  --exclude="${REPO_NAME}/env/*" \
  --exclude='*/.venv' \
  --exclude='*/.venv/*' \
  --exclude='*/venv' \
  --exclude='*/venv/*' \
  --exclude='*/env' \
  --exclude='*/env/*' \
  --exclude='*/__pycache__' \
  --exclude='*/__pycache__/*' \
  --exclude='*/.pytest_cache' \
  --exclude='*/.pytest_cache/*' \
  --exclude='*.pyc' \
  --exclude="${REPO_NAME}/deploy/linux_offline/build/work" \
  --exclude="${REPO_NAME}/deploy/linux_offline/dist" \
  --exclude="${REPO_NAME}/deploy/linux_offline/.cache" \
  --exclude="${REPO_NAME}/deploy/linux_offline/.work" \
  --exclude="${REPO_NAME}/ai-scanner/server.stdout.log" \
  --exclude="${REPO_NAME}/ai-scanner/server.stderr.log" \
  --exclude="${REPO_NAME}/tmp_fast_regression.txt" \
  --exclude="${REPO_NAME}/tmp_full_regression.txt" \
  -czf "${OUTPUT_PATH}" "${REPO_NAME}"

echo "[ok] package created: ${OUTPUT_PATH}"
ls -lh "${OUTPUT_PATH}"
