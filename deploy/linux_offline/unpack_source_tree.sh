#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "Usage: bash deploy/linux_offline/unpack_source_tree.sh <source-tar.gz> [target-dir]"
    exit 1
fi

SOURCE_TARBALL="$1"
TARGET_DIR="${2:-/opt}"

[[ -f "${SOURCE_TARBALL}" ]] || { echo "[error] tarball not found: ${SOURCE_TARBALL}"; exit 1; }
[[ -d "${TARGET_DIR}" ]] || { echo "[error] target dir not found: ${TARGET_DIR}"; exit 1; }

echo "[unpack] tarball   = ${SOURCE_TARBALL}"
echo "[unpack] target    = ${TARGET_DIR}"

tar xzf "${SOURCE_TARBALL}" -C "${TARGET_DIR}"

TOP_DIR="$(tar tzf "${SOURCE_TARBALL}" | head -1 | cut -d/ -f1)"
[[ -n "${TOP_DIR}" ]] || { echo "[error] unable to detect top directory from tarball"; exit 1; }

EXTRACTED_DIR="${TARGET_DIR%/}/${TOP_DIR}"

echo "[ok] extracted to: ${EXTRACTED_DIR}"
echo "[next] preloaded assets check:"
echo "       find \"${EXTRACTED_DIR}/deploy/linux_offline/preloaded_runtime_assets\" -maxdepth 2 -type f | head"
echo "[next] rebuild:"
echo "       cd \"${EXTRACTED_DIR}\""
echo "       BUILD_PIP_LOG_LEVEL=verbose bash deploy/linux_offline/build_bundle.sh"
echo "[next] build log:"
echo "       tail -f \"${EXTRACTED_DIR}/deploy/linux_offline/logs\"/build_bundle-*.log"
echo "[tip]   If warmup fails, the preloaded offline assets are incomplete; do not keep BUILD_SKIP_WARMUP=1 for the final bundle."
