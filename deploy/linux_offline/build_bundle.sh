#!/usr/bin/env bash
# build_bundle.sh — 在外网 Linux 构建机上打出离线部署包 tar.gz
#
# 用法：
#   cd <repo-root>
#   bash deploy/linux_offline/build_bundle.sh
#
# 输出：
#   deploy/linux_offline/dist/ai-scanner-linux-offline-YYYYMMDD.tar.gz
#
# 前提：
#   - 运行在 Linux x86_64（有外网）
#   - git submodule 已初始化（llm-guard / skill-scanner / mcp-scanner / nova-proximity）
#   - 已安装：bash curl tar gzip python3（仅用于引导，后续使用独立运行时）

set -euo pipefail

# ────────────────────────────────────────────────────────────────────────────
# 0. 颜色 / 日志帮助函数
# ────────────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
log()  { echo -e "${CYAN}[build]${NC} $*"; }
ok()   { echo -e "${GREEN}[ok]${NC}   $*"; }
warn() { echo -e "${YELLOW}[warn]${NC} $*"; }
die()  { echo -e "${RED}[error]${NC} $*" >&2; exit 1; }

# Temporary fallback for the current release line. Keep this overridable so
# future builds can pass a different version without editing the script again.
: "${BUILD_PRETEND_VERSION:=2.0.4}"
# Keep the shipped offline bundle lean by default. Optional anonymize assets
# remain available for future use via an explicit opt-in.
: "${BUILD_INCLUDE_ANONYMIZE_ASSETS:=0}"
# Default to the CPU-only torch wheel so the offline bundle does not pull in
# the full CUDA dependency set unless a future build explicitly opts out.
: "${BUILD_TORCH_PROFILE:=cpu}"
: "${BUILD_TORCH_VERSION:=2.11.0}"
: "${BUILD_TORCH_CPU_INDEX_URL:=https://download.pytorch.org/whl/cpu}"

dist_env_suffix() {
    local dist_name="$1"
    local suffix="${dist_name^^}"
    suffix="${suffix//[^A-Z0-9]/_}"
    printf '%s\n' "${suffix}"
}

resolve_build_version_override() {
    local dist_name="$1"
    local dist_var="SETUPTOOLS_SCM_PRETEND_VERSION_FOR_$(dist_env_suffix "${dist_name}")"

    if [[ -n "${BUILD_PRETEND_VERSION:-}" ]]; then
        printf '%s\n' "${BUILD_PRETEND_VERSION}"
        return 0
    fi
    if [[ -n "${!dist_var:-}" ]]; then
        printf '%s\n' "${!dist_var}"
        return 0
    fi
    if [[ -n "${SETUPTOOLS_SCM_PRETEND_VERSION:-}" ]]; then
        printf '%s\n' "${SETUPTOOLS_SCM_PRETEND_VERSION}"
        return 0
    fi
    return 1
}

apply_build_version_override() {
    local dist_name="$1"
    local dist_var="SETUPTOOLS_SCM_PRETEND_VERSION_FOR_$(dist_env_suffix "${dist_name}")"
    local version=""

    if version="$(resolve_build_version_override "${dist_name}")"; then
        export BUILD_PRETEND_VERSION="${version}"
        export SETUPTOOLS_SCM_PRETEND_VERSION="${version}"
        export "${dist_var}=${version}"
        log "Version override active for ${dist_name}: ${version}"
        log "Version env snapshot: BUILD_PRETEND_VERSION=${BUILD_PRETEND_VERSION}, SETUPTOOLS_SCM_PRETEND_VERSION=${SETUPTOOLS_SCM_PRETEND_VERSION}, ${dist_var}=${version}"
    else
        warn "No build version override detected for ${dist_name}; dynamic VCS versioning will read from git metadata"
    fi
}

build_local_wheel() {
    local dist_name="$1"
    local package_dir="$2"

    apply_build_version_override "${dist_name}"
    log "Building local wheel for ${dist_name} ..."
    "${VENV_PIP}" wheel \
        --no-deps \
        --wheel-dir "${WHEELHOUSE_DIR}" \
        "${package_dir}" \
        || die "Local wheel build failed for ${dist_name}; please inspect the pip wheel output above"
}

prune_optional_runtime_assets() {
    local cache_root="$1"

    rm -rf "${cache_root}/huggingface/hub/models--Isotonic--deberta-v3-base_finetuned_ai4privacy_v2"
    rm -rf "${cache_root}/nltk_data/corpora/stopwords"
    rm -f  "${cache_root}/nltk_data/corpora/stopwords.zip"
    rm -rf "${cache_root}/nltk_data/taggers/averaged_perceptron_tagger"
    rm -f  "${cache_root}/nltk_data/taggers/averaged_perceptron_tagger.zip"
}

PIP_LOG_LEVEL="${BUILD_PIP_LOG_LEVEL:-normal}"
case "${PIP_LOG_LEVEL}" in
    quiet)        PIP_LOG_ARGS=(--quiet) ;;
    normal|"")    PIP_LOG_ARGS=() ;;
    verbose)      PIP_LOG_ARGS=(-v) ;;
    very-verbose) PIP_LOG_ARGS=(-vv) ;;
    *)
        die "BUILD_PIP_LOG_LEVEL only supports quiet / normal / verbose / very-verbose, got: ${PIP_LOG_LEVEL}"
        ;;
esac

GPU_LOCK_PATTERN='^(nvidia-|cuda-|triton==)'
GPU_WHEEL_PATTERN='^(nvidia|cuda|triton)[-_]'

# ────────────────────────────────────────────────────────────────────────────
# 1. 平台检查
# ────────────────────────────────────────────────────────────────────────────
[[ "$(uname -s)" == "Linux" ]]   || die "必须在 Linux 上运行，当前：$(uname -s)"
[[ "$(uname -m)" == "x86_64" ]]  || die "必须在 x86_64 架构上运行，当前：$(uname -m)"

# ────────────────────────────────────────────────────────────────────────────
# 2. 路径计算
# ────────────────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
BUILD_DIR="${SCRIPT_DIR}/build"
DIST_DIR="${SCRIPT_DIR}/dist"
WORK_DIR="${BUILD_DIR}/work"
BUNDLE_NAME="ai-scanner-linux-offline"
BUNDLE_DIR="${WORK_DIR}/${BUNDLE_NAME}"
DATE_TAG="$(date +%Y%m%d)"
TARBALL="${DIST_DIR}/${BUNDLE_NAME}-${DATE_TAG}.tar.gz"
PRELOADED_RUNTIME_ASSETS_DIR="${BUILD_PRELOADED_RUNTIME_ASSETS_DIR:-${SCRIPT_DIR}/preloaded_runtime_assets}"
PRELOADED_WHEELS_DIR="${PRELOADED_RUNTIME_ASSETS_DIR}/wheels"
WHEELHOUSE_DIR="${BUNDLE_DIR}/runtime/wheelhouse"
PRELOADED_ASSETS_OFFLINE_VALIDATION=0
SPACY_MODEL_PACKAGE="${BUILD_SPACY_MODEL_PACKAGE:-en-core-web-sm}"
TORCH_CONSTRAINT_TEMPLATE="${SCRIPT_DIR}/constraints-torch-cpu.txt"
TORCH_CONSTRAINT_FILE="${BUILD_DIR}/constraints-torch-cpu.lock"
BUILD_LOG_DIR="${BUILD_LOG_DIR:-${SCRIPT_DIR}/logs}"
BUILD_LOG_TS="$(date +%Y%m%d-%H%M%S)"
BUILD_LOG_FILE="${BUILD_LOG_FILE:-${BUILD_LOG_DIR}/build_bundle-${BUILD_LOG_TS}.log}"
BUILD_ENABLE_FILE_LOG="${BUILD_ENABLE_FILE_LOG:-1}"

PIP_RESOLVE_ARGS=()

mkdir -p "${BUILD_LOG_DIR}"
if [[ "${BUILD_ENABLE_FILE_LOG}" == "1" ]]; then
    touch "${BUILD_LOG_FILE}" || die "无法创建构建日志文件：${BUILD_LOG_FILE}"
    exec > >(tee -a "${BUILD_LOG_FILE}") 2>&1
fi

log "构建日志文件 = ${BUILD_LOG_FILE}"
log "pip log level = ${PIP_LOG_LEVEL}"
log "REPO_ROOT  = ${REPO_ROOT}"
log "BUILD_DIR  = ${BUILD_DIR}"
log "BUNDLE_DIR = ${BUNDLE_DIR}"
log "TARBALL    = ${TARBALL}"

case "${BUILD_TORCH_PROFILE}" in
    cpu)
        [[ -f "${TORCH_CONSTRAINT_TEMPLATE}" ]] || die "Torch CPU constraint template missing: ${TORCH_CONSTRAINT_TEMPLATE}"
        mkdir -p "${BUILD_DIR}"
        sed "s/__TORCH_CPU_VERSION__/${BUILD_TORCH_VERSION}/g" \
            "${TORCH_CONSTRAINT_TEMPLATE}" > "${TORCH_CONSTRAINT_FILE}"
        PIP_RESOLVE_ARGS+=(--constraint "${TORCH_CONSTRAINT_FILE}" --extra-index-url "${BUILD_TORCH_CPU_INDEX_URL}")
        log "torch profile = cpu-only (${BUILD_TORCH_VERSION}+cpu)"
        log "torch cpu index = ${BUILD_TORCH_CPU_INDEX_URL}"
        ;;
    default)
        warn "torch profile = default (CUDA-capable wheels may be resolved)"
        ;;
    *)
        die "BUILD_TORCH_PROFILE only supports cpu / default, got: ${BUILD_TORCH_PROFILE}"
        ;;
esac

check_lock_for_gpu_packages() {
    local lock_file="$1"
    local hits

    hits="$(grep -E "${GPU_LOCK_PATTERN}" "${lock_file}" || true)"
    if [[ -n "${hits}" ]]; then
        echo "${hits}"
        die "GPU packages leaked into ${lock_file}. The default shipped profile must remain CPU-only."
    fi
}

check_wheelhouse_for_gpu_packages() {
    local wheelhouse_dir="$1"
    local hits

    hits="$(find "${wheelhouse_dir}" -maxdepth 1 -type f -printf '%f\n' | grep -Ei "${GPU_WHEEL_PATTERN}" || true)"
    if [[ -n "${hits}" ]]; then
        echo "${hits}"
        die "GPU wheel artifacts leaked into ${wheelhouse_dir}. The default shipped profile must remain CPU-only."
    fi
}

# ────────────────────────────────────────────────────────────────────────────
# 3. 检查 submodule 是否已初始化
# ────────────────────────────────────────────────────────────────────────────
for sub in llm-guard skill-scanner mcp-scanner nova-proximity; do
    sub_dir="${REPO_ROOT}/${sub}"
    if [[ ! -d "${sub_dir}" ]] || [[ -z "$(ls -A "${sub_dir}" 2>/dev/null)" ]]; then
        die "submodule '${sub}' 目录为空，请先执行：git submodule update --init --recursive"
    fi
done
ok "submodule 检查通过"

# ────────────────────────────────────────────────────────────────────────────
# 4. 准备目录
# ────────────────────────────────────────────────────────────────────────────
rm -rf "${WORK_DIR}"
mkdir -p "${WORK_DIR}" "${DIST_DIR}"
mkdir -p "${BUNDLE_DIR}/"{app,runtime/{python,wheelhouse,cache,bootstrap},config,data,logs,run,docs}
mkdir -p "${WHEELHOUSE_DIR}"

# ────────────────────────────────────────────────────────────────────────────
# 5. 下载 python-build-standalone Python 3.11
# ────────────────────────────────────────────────────────────────────────────
PY_VERSION="3.11.12"
PBS_TAG="20250409"
PBS_FILENAME="cpython-${PY_VERSION}+${PBS_TAG}-x86_64-unknown-linux-gnu-install_only.tar.gz"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${PBS_FILENAME}"
PBS_CACHE="${BUILD_DIR}/python-runtime/${PBS_FILENAME}"

mkdir -p "${BUILD_DIR}/python-runtime"

if [[ -f "${PBS_CACHE}" ]]; then
    log "Python 运行时已缓存，跳过下载：${PBS_CACHE}"
else
    log "下载 python-build-standalone Python ${PY_VERSION} ..."
    curl -fL --progress-bar -o "${PBS_CACHE}" "${PBS_URL}" \
        || die "Python 运行时下载失败，URL：${PBS_URL}"
fi
ok "Python 运行时已就绪"

# 解压便携 Python 到 bundle runtime/python/
log "解压 Python 运行时到 bundle ..."
tar xzf "${PBS_CACHE}" -C "${BUNDLE_DIR}/runtime/python" --strip-components=1
BUNDLE_PYTHON="${BUNDLE_DIR}/runtime/python/bin/python3"
[[ -x "${BUNDLE_PYTHON}" ]] || die "Python 运行时解压失败，未找到：${BUNDLE_PYTHON}"
BUNDLE_PY_VER="$("${BUNDLE_PYTHON}" --version)"
ok "Bundle Python：${BUNDLE_PY_VER}"

# ────────────────────────────────────────────────────────────────────────────
# 6. 创建安装用临时 venv
# ────────────────────────────────────────────────────────────────────────────
INSTALL_VENV="${BUILD_DIR}/venv-install"
log "创建安装 venv：${INSTALL_VENV}"
"${BUNDLE_PYTHON}" -m venv "${INSTALL_VENV}"
VENV_PIP="${INSTALL_VENV}/bin/pip"
"${VENV_PIP}" install --upgrade pip setuptools wheel "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}"

# ────────────────────────────────────────────────────────────────────────────
# 7. 安装全量依赖
# ────────────────────────────────────────────────────────────────────────────
log "安装 ai-scanner/requirements.txt ..."
"${VENV_PIP}" install -r "${REPO_ROOT}/ai-scanner/requirements.txt" "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}"

log "安装 nova-proximity/requirements.txt ..."
# nova-hunting 可能不在 PyPI，若失败则尝试从本地源码安装
if ! "${VENV_PIP}" install -r "${REPO_ROOT}/nova-proximity/requirements.txt" "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}"; then
    warn "nova-proximity/requirements.txt 部分包安装失败，尝试单独处理 nova-hunting ..."
    # 跳过 nova-hunting，先安装其余依赖
    grep -v 'nova-hunting' "${REPO_ROOT}/nova-proximity/requirements.txt" \
        | "${VENV_PIP}" install -r /dev/stdin "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}" || true
fi

log "安装 llm-guard（源码）..."
"${VENV_PIP}" install -e "${REPO_ROOT}/llm-guard" "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}"

log "安装 skill-scanner（源码）..."
apply_build_version_override "cisco-ai-skill-scanner"
"${VENV_PIP}" install -e "${REPO_ROOT}/skill-scanner" "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}"

log "安装 mcp-scanner（源码）..."
"${VENV_PIP}" install -e "${REPO_ROOT}/mcp-scanner" "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}"

# 安装 nova-proximity 作为本地包（捕获 nova-hunting 等本地依赖）
log "安装 nova-proximity（源码，忽略 nova-hunting）..."
if [[ -f "${REPO_ROOT}/nova-proximity/setup.py" ]] || [[ -f "${REPO_ROOT}/nova-proximity/pyproject.toml" ]]; then
    "${VENV_PIP}" install -e "${REPO_ROOT}/nova-proximity" "${PIP_LOG_ARGS[@]}" "${PIP_RESOLVE_ARGS[@]}" || \
        warn "nova-proximity 源码安装失败（无 setup.py/pyproject.toml），已跳过"
fi

ok "全量依赖安装完成"

# ────────────────────────────────────────────────────────────────────────────
# 8. 预热模型缓存（运行 warmup_runtime_assets.py）
# ────────────────────────────────────────────────────────────────────────────
if [[ -d "${PRELOADED_RUNTIME_ASSETS_DIR}" ]] && find "${PRELOADED_RUNTIME_ASSETS_DIR}" -mindepth 1 -print -quit >/dev/null 2>&1; then
    log "Copying preloaded runtime assets from ${PRELOADED_RUNTIME_ASSETS_DIR} ..."
    mkdir -p "${BUNDLE_DIR}/runtime/cache"
    rsync -a --exclude 'wheels/' "${PRELOADED_RUNTIME_ASSETS_DIR}/" "${BUNDLE_DIR}/runtime/cache/"
    if [[ "${BUILD_INCLUDE_ANONYMIZE_ASSETS}" != "1" ]]; then
        log "Pruning optional anonymize runtime assets from bundle cache ..."
        prune_optional_runtime_assets "${BUNDLE_DIR}/runtime/cache"
    fi
    PRELOADED_ASSETS_OFFLINE_VALIDATION=1
    ok "Preloaded runtime assets copied into bundle cache"
fi

if [[ "${BUILD_INCLUDE_ANONYMIZE_ASSETS}" == "1" ]]     && [[ -d "${PRELOADED_WHEELS_DIR}" ]]     && find "${PRELOADED_WHEELS_DIR}" -mindepth 1 -name '*.whl' -print -quit >/dev/null 2>&1; then
    log "Copying preloaded runtime wheels from ${PRELOADED_WHEELS_DIR} ..."
    rsync -a "${PRELOADED_WHEELS_DIR}/" "${WHEELHOUSE_DIR}/"
    ok "Preloaded runtime wheels copied into wheelhouse"

    if ls "${WHEELHOUSE_DIR}"/en_core_web_sm-*.whl >/dev/null 2>&1; then
        log "Installing preloaded spaCy model wheel into the build venv ..."
        "${VENV_PIP}" install --no-index --find-links "${WHEELHOUSE_DIR}" "${SPACY_MODEL_PACKAGE}" "${PIP_LOG_ARGS[@]}"             || die "Failed to install the preloaded spaCy model wheel into the build venv"
        ok "Preloaded spaCy model wheel installed into the build venv"
    fi
elif [[ "${BUILD_INCLUDE_ANONYMIZE_ASSETS}" != "1" ]]; then
    log "Skipping optional anonymize wheels for the default shipped runtime profile"
fi

if [[ "${BUILD_SKIP_WARMUP:-0}" == "1" ]]; then
    warn "BUILD_SKIP_WARMUP=1; skipping warmup_runtime_assets.py for validation/debug builds"
else
    log "Running warmup_runtime_assets.py to prefetch runtime assets ..."
    export HF_HOME="${BUNDLE_DIR}/runtime/cache/huggingface"
    export TRANSFORMERS_CACHE="${BUNDLE_DIR}/runtime/cache/huggingface/hub"
    export XDG_CACHE_HOME="${BUNDLE_DIR}/runtime/cache/xdg"
    export NLTK_DATA="${BUNDLE_DIR}/runtime/cache/nltk_data"
    mkdir -p "${HF_HOME}" "${TRANSFORMERS_CACHE}" "${XDG_CACHE_HOME}" "${NLTK_DATA}"

    if [[ "${PRELOADED_ASSETS_OFFLINE_VALIDATION}" == "1" ]]; then
        log "Validating the preloaded runtime assets in offline mode ..."
        export TRANSFORMERS_OFFLINE=1
        export HF_DATASETS_OFFLINE=1
        export HF_HUB_OFFLINE=1
    fi

    warmup_status=0
    warmup_args=(
        --bundle-root "${BUNDLE_DIR}"
        --app-root "${REPO_ROOT}"
    )
    if [[ "${BUILD_INCLUDE_ANONYMIZE_ASSETS}" == "1" ]]; then
        log "Including optional anonymize runtime assets in warmup validation"
        warmup_args+=(--include-anonymize)
    else
        log "Warmup profile = default shipped runtime (skip optional anonymize assets)"
        warmup_args+=(--skip-anonymize)
    fi
    "${INSTALL_VENV}/bin/python" "${SCRIPT_DIR}/warmup_runtime_assets.py" "${warmup_args[@]}" || warmup_status=$?

    if [[ ${warmup_status} -ne 0 ]]; then
        if [[ "${BUILD_ALLOW_WARMUP_FAILURE:-0}" == "1" ]]; then
            warn "warmup_runtime_assets.py failed but BUILD_ALLOW_WARMUP_FAILURE=1 is set; runtime cache may be incomplete"
        else
            die "warmup_runtime_assets.py failed; offline runtime assets are incomplete"
        fi
    fi

    ok "Runtime asset warmup completed (or was skipped)"
    # Reset cache-related environment variables so later steps stay clean
    unset HF_HOME TRANSFORMERS_CACHE XDG_CACHE_HOME NLTK_DATA
    unset TRANSFORMERS_OFFLINE HF_DATASETS_OFFLINE HF_HUB_OFFLINE
fi

# 9. 为本地源码包构建 wheel，写入 wheelhouse
#    llm-guard / skill-scanner / mcp-scanner 以 editable 方式安装在 venv 中，
#    pip download 无法从 PyPI 拉取它们的本地定制版本，必须在此显式 build wheel。
# ────────────────────────────────────────────────────────────────────────────
mkdir -p "${WHEELHOUSE_DIR}"

log "构建本地源码包 wheel（llm-guard / skill-scanner / mcp-scanner）..."
build_local_wheel "llm-guard" "${REPO_ROOT}/llm-guard"
build_local_wheel "cisco-ai-skill-scanner" "${REPO_ROOT}/skill-scanner"
build_local_wheel "cisco-ai-mcp-scanner" "${REPO_ROOT}/mcp-scanner"
ok "本地源码包 wheel 已写入 wheelhouse"

# ────────────────────────────────────────────────────────────────────────────
# 10. 导出 requirements.lock（本地包以 name==version 形式写入，wheel 已在 wheelhouse）
# ────────────────────────────────────────────────────────────────────────────
LOCK_FILE="${BUILD_DIR}/requirements.lock"
log "导出 requirements.lock ..."

# pip freeze 输出本地 editable 包为 -e file://... 路径，需替换为 name==version
"${VENV_PIP}" freeze > "${BUILD_DIR}/freeze_raw.txt"

"${INSTALL_VENV}/bin/python" - \
    "${BUILD_DIR}/freeze_raw.txt" \
    "${VENV_PIP}" \
    "${LOCK_FILE}" <<'PYEOF'
import subprocess, sys

raw = open(sys.argv[1]).read()
lines = raw.strip().splitlines()
clean = []
local_version_pkgs = [
    'llm-guard',
    'cisco-ai-skill-scanner',
    'cisco-ai-mcp-scanner',
    'en-core-web-sm',
]
replaced_prefixes = {pkg.lower() for pkg in local_version_pkgs}
for line in lines:
    stripped = line.strip()
    if line.startswith('-e ') or line.startswith('--editable') or not stripped or line.startswith('#'):
        continue

    normalized = stripped.lower()
    if any(normalized.startswith(f'{pkg} @') or normalized.startswith(f'{pkg}==') for pkg in replaced_prefixes):
        continue

    clean.append(line)

result = subprocess.run(
    [sys.argv[2], 'show'] + local_version_pkgs,
    capture_output=True, text=True
)
current_block = []
for raw_line in (result.stdout + '\n\n').splitlines():
    if raw_line.strip() == '' and current_block:
        name = version = None
        for block_line in current_block:
            if block_line.startswith('Name:'):
                name = block_line.split(':', 1)[1].strip()
            if block_line.startswith('Version:'):
                version = block_line.split(':', 1)[1].strip()
        if name and version:
            clean.append(f'{name}=={version}')
        current_block = []
    elif raw_line.strip():
        current_block.append(raw_line)

open(sys.argv[3], 'w').write('\n'.join(clean) + '\n')
print(f"[lock] Wrote {len(clean)} dependency lines to {sys.argv[3]}")
PYEOF

ok "requirements.lock 已生成：${LOCK_FILE}"

if [[ "${BUILD_TORCH_PROFILE}" == "cpu" ]]; then
    log "校验 requirements.lock 未混入 GPU 依赖 ..."
    check_lock_for_gpu_packages "${LOCK_FILE}"
    ok "requirements.lock 保持 CPU-only"
fi

# ────────────────────────────────────────────────────────────────────────────
# 11. 下载第三方依赖 wheel 到 wheelhouse
#     本地包（llm-guard 等）已在步骤 9 构建并放入 wheelhouse，从下载清单中排除，
#     避免 pip download 用 PyPI 上的版本覆盖本地定制版 wheel。
# ────────────────────────────────────────────────────────────────────────────
# 生成"仅第三方"下载清单：过滤掉已有本地 wheel 的包
LOCAL_PKGS_RE='^(llm-guard|cisco-ai-skill-scanner|cisco-ai-mcp-scanner|en-core-web-sm)=='
grep -vE "${LOCAL_PKGS_RE}" "${LOCK_FILE}" > "${BUILD_DIR}/requirements-download.lock"

log "下载第三方依赖（第一轮：manylinux2014_x86_64 binary wheel）..."
"${VENV_PIP}" download \
    --dest "${WHEELHOUSE_DIR}" \
    --requirement "${BUILD_DIR}/requirements-download.lock" \
    --platform manylinux2014_x86_64 \
    --python-version 311 \
    --implementation cp \
    --abi cp311 \
    --only-binary :all: \
    "${PIP_RESOLVE_ARGS[@]}" \
    "${PIP_LOG_ARGS[@]}" \
    2>/dev/null \
    || true  # pure-python 包没有 binary wheel 属正常，第二轮补充

log "下载第三方依赖（第二轮：pure-python / any-platform 补充）..."
"${VENV_PIP}" download \
    --dest "${WHEELHOUSE_DIR}" \
    --requirement "${BUILD_DIR}/requirements-download.lock" \
    "${PIP_RESOLVE_ARGS[@]}" \
    "${PIP_LOG_ARGS[@]}" \
    || die "第三方依赖下载失败，请检查网络或 PyPI 可访问性（查看上方 pip 错误信息）"

ok "依赖下载完成：$(ls "${WHEELHOUSE_DIR}" | wc -l) 个文件"

if [[ "${BUILD_TORCH_PROFILE}" == "cpu" ]]; then
    log "校验 wheelhouse 未混入 GPU 相关产物 ..."
    check_wheelhouse_for_gpu_packages "${WHEELHOUSE_DIR}"
    ok "wheelhouse 保持 CPU-only"
fi

# ────────────────────────────────────────────────────────────────────────────
# 12. 校验 wheelhouse 完整性（fail-fast，确保不产出 broken bundle）
# ────────────────────────────────────────────────────────────────────────────
log "校验 wheelhouse 完整性（pip install --dry-run）..."
"${VENV_PIP}" install \
    --no-index \
    --find-links "${WHEELHOUSE_DIR}" \
    --dry-run \
    -r "${LOCK_FILE}" \
    || die "wheelhouse 完整性校验失败！requirements.lock 中有包无法从 wheelhouse 满足。
  说明：
    - 某个包的 wheel 缺失或平台不匹配（manylinux2014_x86_64 / cp311）
    - 某个包仅下载到了 sdist（.tar.gz），但部署侧不支持从 sdist 安装
  建议：
    - 检查上方 pip 输出，找到缺失的包名
    - 手动补充：pip wheel --no-deps <pkg> --wheel-dir wheelhouse/
    - 或在与目标机更接近的 Linux 环境（相同 glibc / 发行版）重新执行构建"
ok "wheelhouse 完整性校验通过（$(ls "${WHEELHOUSE_DIR}"/*.whl 2>/dev/null | wc -l) 个 wheel）"

# ────────────────────────────────────────────────────────────────────────────
# 10. 组装 app/ 源码快照
# ────────────────────────────────────────────────────────────────────────────
log "复制源码到 bundle/app/ ..."

copy_src() {
    local src="$1"
    local dst="$2"
    mkdir -p "${dst}"
    rsync -a --quiet \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        --exclude='.venv' \
        --exclude='venv' \
        --exclude='.git' \
        --exclude='*.egg-info' \
        --exclude='build' \
        --exclude='dist' \
        --exclude='.env' \
        --exclude='data/' \
        --exclude='logs/' \
        --exclude='run/' \
        "${src}/" "${dst}/"
}

copy_required_runtime_data_dir() {
    local label="$1"
    local src="$2"
    local dst="$3"
    local file_count

    [[ -d "${src}" ]] || die "Required runtime data directory not found: ${src}"

    log "Bundling ${label} runtime data ..."
    mkdir -p "${dst}"
    rsync -a --quiet \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        "${src}/" "${dst}/"

    file_count="$(find "${dst}" -type f | wc -l | tr -d ' ')"
    [[ "${file_count}" != "0" ]] || die "${label} runtime data bundle is empty: ${dst}"
    ok "${label} runtime data bundled (${file_count} files)"
}

copy_src "${REPO_ROOT}/ai-scanner"    "${BUNDLE_DIR}/app/ai-scanner"
copy_src "${REPO_ROOT}/llm-guard"     "${BUNDLE_DIR}/app/llm-guard"
copy_src "${REPO_ROOT}/skill-scanner" "${BUNDLE_DIR}/app/skill-scanner"
copy_src "${REPO_ROOT}/mcp-scanner"   "${BUNDLE_DIR}/app/mcp-scanner"
copy_src "${REPO_ROOT}/nova-proximity" "${BUNDLE_DIR}/app/nova-proximity"

# copy_src 通用过滤器带有 --exclude='data/'，用于屏蔽运行期产生的 DB/日志目录。
# 但 skill-scanner / mcp-scanner 的 data/ 下放的是运行时必需的静态策略和规则，
# 必须在这里显式补入，否则离线包首次部署后无法直接完成基础验收。
copy_required_runtime_data_dir \
    "skill_scanner" \
    "${REPO_ROOT}/skill-scanner/skill_scanner/data" \
    "${BUNDLE_DIR}/app/skill-scanner/skill_scanner/data"

copy_required_runtime_data_dir \
    "mcp_scanner" \
    "${REPO_ROOT}/mcp-scanner/mcpscanner/data" \
    "${BUNDLE_DIR}/app/mcp-scanner/mcpscanner/data"

ok "源码快照完成"

# ────────────────────────────────────────────────────────────────────────────
# 11. 复制运维脚本和快速指引
# ────────────────────────────────────────────────────────────────────────────
log "复制 all_in_one.sh / self_test.py / QUICKSTART.md / requirements.lock ..."
cp "${SCRIPT_DIR}/all_in_one.sh"                   "${BUNDLE_DIR}/all_in_one.sh"
cp "${SCRIPT_DIR}/self_test.py"                    "${BUNDLE_DIR}/self_test.py"
cp "${SCRIPT_DIR}/templates/README-QuickStart.md"  "${BUNDLE_DIR}/docs/QUICKSTART.md"
cp "${SCRIPT_DIR}/templates/service.env.example"   "${BUNDLE_DIR}/config/service.env.example"
cp "${LOCK_FILE}"                                  "${BUNDLE_DIR}/runtime/requirements.lock"
chmod +x "${BUNDLE_DIR}/all_in_one.sh"

# ────────────────────────────────────────────────────────────────────────────
# 12. 生成 manifest.json
# ────────────────────────────────────────────────────────────────────────────
log "生成 manifest.json ..."

get_commit() {
    local dir="$1"
    git -C "${dir}" rev-parse HEAD 2>/dev/null || echo "unknown"
}

MAIN_COMMIT="$(get_commit "${REPO_ROOT}")"
LLM_GUARD_COMMIT="$(get_commit "${REPO_ROOT}/llm-guard")"
SKILL_SCANNER_COMMIT="$(get_commit "${REPO_ROOT}/skill-scanner")"
MCP_SCANNER_COMMIT="$(get_commit "${REPO_ROOT}/mcp-scanner")"
NOVA_COMMIT="$(get_commit "${REPO_ROOT}/nova-proximity")"
PY_ACTUAL_VER="$("${BUNDLE_PYTHON}" --version 2>&1)"

cat > "${BUNDLE_DIR}/manifest.json" <<MANIFEST
{
  "build_time": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")",
  "bundle_name": "${BUNDLE_NAME}",
  "target_platform": "linux-x86_64",
  "python_version": "${PY_ACTUAL_VER}",
  "commits": {
    "ai-security-static-scanner": "${MAIN_COMMIT}",
    "llm-guard": "${LLM_GUARD_COMMIT}",
    "skill-scanner": "${SKILL_SCANNER_COMMIT}",
    "mcp-scanner": "${MCP_SCANNER_COMMIT}",
    "nova-proximity": "${NOVA_COMMIT}"
  },
  "wheelhouse_count": $(ls "${WHEELHOUSE_DIR}" | wc -l)
}
MANIFEST

ok "manifest.json 已生成"

# ────────────────────────────────────────────────────────────────────────────
# 13. 打包 tar.gz
# ────────────────────────────────────────────────────────────────────────────
log "打包为 tar.gz ..."
cd "${WORK_DIR}"
tar czf "${TARBALL}" "${BUNDLE_NAME}/"
TARBALL_SIZE="$(du -sh "${TARBALL}" | cut -f1)"
ok "打包完成：${TARBALL}（${TARBALL_SIZE}）"
ok "构建日志：${BUILD_LOG_FILE}"

# ────────────────────────────────────────────────────────────────────────────
# 14. 完成提示
# ────────────────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  离线包构建完成！${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════${NC}"
echo ""
echo "  产物路径：${TARBALL}"
echo "  包体大小：${TARBALL_SIZE}"
echo "  构建日志：${BUILD_LOG_FILE}"
echo ""
echo "  内网部署步骤："
echo "    1. 将 tar.gz 拷贝到目标机"
echo "    2. tar xzf ${BUNDLE_NAME}-${DATE_TAG}.tar.gz"
echo "    3. cd ${BUNDLE_NAME}"
echo "    4. ./all_in_one.sh"
echo ""
echo "  详细说明参见：docs/delivery/API离线Linux部署说明.md"
echo ""
