#!/usr/bin/env bash
# all_in_one.sh — 离线 Linux 部署唯一入口
#
# 用法：
#   ./all_in_one.sh              # 等价于 up（按需安装 + 启动 + 探活）
#   ./all_in_one.sh up           # 同上
#   ./all_in_one.sh install      # 仅安装（创建 venv、pip 离线安装、生成配置）
#   ./all_in_one.sh start        # 仅启动服务
#   ./all_in_one.sh stop         # 停止服务
#   ./all_in_one.sh restart      # 重启服务
#   ./all_in_one.sh status       # 查看运行状态
#   ./all_in_one.sh logs         # 实时查看日志
#   ./all_in_one.sh self-test    # 执行最小验收自测
#
# 前提：
#   - bundle 已完整解压（含 runtime/python、runtime/wheelhouse、app/ 等）
#   - 目标机具备：bash tar gzip mkdir rm ps kill curl（或 wget）
#   - 不需要外网连接

set -euo pipefail

# ────────────────────────────────────────────────────────────────────────────
# 0. 路径与常量
# ────────────────────────────────────────────────────────────────────────────
BUNDLE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

APP_DIR="${BUNDLE_ROOT}/app/ai-scanner"
RUNTIME_DIR="${BUNDLE_ROOT}/runtime"
PYTHON_BIN="${RUNTIME_DIR}/python/bin/python3"
VENV_DIR="${RUNTIME_DIR}/venv"
VENV_PYTHON="${VENV_DIR}/bin/python"
VENV_PIP="${VENV_DIR}/bin/pip"
WHEELHOUSE_DIR="${RUNTIME_DIR}/wheelhouse"
CACHE_DIR="${RUNTIME_DIR}/cache"
CONFIG_DIR="${BUNDLE_ROOT}/config"
ENV_FILE="${CONFIG_DIR}/service.env"
ENV_EXAMPLE="${CONFIG_DIR}/service.env.example"
DATA_DIR="${BUNDLE_ROOT}/data"
LOGS_DIR="${BUNDLE_ROOT}/logs"
RUN_DIR="${BUNDLE_ROOT}/run"
PID_FILE="${RUN_DIR}/ai-scanner.pid"
INSTALLED_FLAG="${RUN_DIR}/.installed"
STDOUT_LOG="${LOGS_DIR}/server.stdout.log"
STDERR_LOG="${LOGS_DIR}/server.stderr.log"

# 颜色
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
log()  { echo -e "${CYAN}[ai-scanner]${NC} $*"; }
ok()   { echo -e "${GREEN}[ok]${NC}          $*"; }
warn() { echo -e "${YELLOW}[warn]${NC}        $*"; }
die()  { echo -e "${RED}[error]${NC}       $*" >&2; exit 1; }

# ────────────────────────────────────────────────────────────────────────────
# 帮助函数：读取 service.env 中的某个键
# ────────────────────────────────────────────────────────────────────────────
env_get() {
    local key="$1"
    local default="${2:-}"
    if [[ -f "${ENV_FILE}" ]]; then
        local val
        val="$(grep -E "^${key}=" "${ENV_FILE}" 2>/dev/null | tail -1 | cut -d'=' -f2- | tr -d '"' | tr -d "'")"
        echo "${val:-${default}}"
    else
        echo "${default}"
    fi
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: install
# ────────────────────────────────────────────────────────────────────────────
cmd_install() {
    log "开始安装 ..."

    # 1. 检查 bundle Python
    [[ -x "${PYTHON_BIN}" ]] || die "未找到 bundle Python：${PYTHON_BIN}
  请确认 bundle 解压完整，或 runtime/python/ 目录存在且可执行。"

    local py_ver
    py_ver="$("${PYTHON_BIN}" --version 2>&1)"
    ok "Bundle Python：${py_ver}"

    # 2. 创建运行期目录
    mkdir -p "${DATA_DIR}" "${LOGS_DIR}" "${RUN_DIR}" "${CONFIG_DIR}"

    # 3. 创建本地 venv
    if [[ ! -f "${VENV_PYTHON}" ]]; then
        log "创建虚拟环境：${VENV_DIR}"
        "${PYTHON_BIN}" -m venv "${VENV_DIR}"
    else
        ok "虚拟环境已存在：${VENV_DIR}"
    fi

    # 4. 升级 pip（离线，不访问外网）
    log "升级 pip（离线）..."
    "${VENV_PIP}" install --upgrade pip --no-index --find-links "${WHEELHOUSE_DIR}" --quiet 2>/dev/null \
        || warn "pip 升级失败（可忽略，继续使用现有版本）"

    # 5. 离线安装全量依赖
    # 优先使用构建阶段生成的 requirements.lock（精确版本锁定）
    local lock_file="${RUNTIME_DIR}/requirements.lock"
    if [[ -f "${lock_file}" ]]; then
        log "从 requirements.lock 离线安装全量依赖 ..."
        "${VENV_PIP}" install \
            --no-index \
            --find-links "${WHEELHOUSE_DIR}" \
            -r "${lock_file}" \
            || die "依赖安装失败，请检查 wheelhouse 是否完整（查看上方 pip 错误信息）。
  提示：
    - 确认 runtime/wheelhouse/ 中有与当前 Linux 版本匹配的 wheel 文件
    - 如果 wheelhouse 缺包，需要在外网构建机上重新执行 build_bundle.sh"
    else
        # 回退：wheelhouse 全量安装（无 lock 文件时）
        warn "未找到 requirements.lock，回退为 wheelhouse 全量安装 ..."
        local whl_list
        whl_list="$(find "${WHEELHOUSE_DIR}" -name '*.whl' -o -name '*.tar.gz' 2>/dev/null | sort)"
        if [[ -z "${whl_list}" ]]; then
            die "wheelhouse 目录为空：${WHEELHOUSE_DIR}，bundle 可能不完整。"
        fi
        # 将所有本地包作为 find-links 源一次性安装，不用逐个循环
        echo "${whl_list}" | xargs "${VENV_PIP}" install \
            --no-index \
            --find-links "${WHEELHOUSE_DIR}" \
            || die "全量 wheel 安装失败，请检查 wheelhouse 完整性。"
    fi

    ok "依赖安装完成"

    # 6. 生成配置文件
    if [[ ! -f "${ENV_FILE}" ]]; then
        if [[ -f "${ENV_EXAMPLE}" ]]; then
            log "从模板生成配置文件：${ENV_FILE}"
            cp "${ENV_EXAMPLE}" "${ENV_FILE}"
            ok "配置文件已生成，请按需编辑：${ENV_FILE}"
        else
            log "生成默认配置文件：${ENV_FILE}"
            cat > "${ENV_FILE}" <<'ENVEOF'
HOST=0.0.0.0
PORT=8080
MAX_UPLOAD_SIZE=52428800
SCAN_TIMEOUT=300
API_AUTH_ENABLED=false
API_KEYS=
LLM_API_KEY=
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_API_VERSION=
LLM_MODEL=glm-4-flashx-250414
LLM_EVALUATOR=openai
AI_DEFENSE_API_KEY=
AI_DEFENSE_ENDPOINT=
ENVEOF
        fi
    else
        ok "配置文件已存在：${ENV_FILE}"
    fi

    # 7. 同步配置到 app/ai-scanner/.env
    log "同步配置到 app/ai-scanner/.env ..."
    cp "${ENV_FILE}" "${APP_DIR}/.env"

    # 8. 写安装完成标记
    echo "installed_at=$(date -u +"%Y-%m-%dT%H:%M:%SZ")" > "${INSTALLED_FLAG}"
    ok "安装完成！标记：${INSTALLED_FLAG}"
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: start
# ────────────────────────────────────────────────────────────────────────────
cmd_start() {
    # 检查是否已安装
    [[ -f "${INSTALLED_FLAG}" ]] || die "服务未安装，请先执行：./all_in_one.sh install"
    [[ -f "${VENV_PYTHON}" ]]    || die "虚拟环境不存在：${VENV_PYTHON}"

    # 检查是否已在运行
    if [[ -f "${PID_FILE}" ]]; then
        local old_pid
        old_pid="$(cat "${PID_FILE}")"
        if kill -0 "${old_pid}" 2>/dev/null; then
            ok "服务已在运行（PID=${old_pid}）"
            return 0
        else
            warn "PID 文件残留，清理旧 PID：${old_pid}"
            rm -f "${PID_FILE}"
        fi
    fi

    # 读取配置
    local host port
    host="$(env_get HOST 0.0.0.0)"
    port="$(env_get PORT 8080)"

    # 同步最新配置到 app/.env
    [[ -f "${ENV_FILE}" ]] && cp "${ENV_FILE}" "${APP_DIR}/.env"

    # 设置缓存环境变量（确保运行时不出网）
    export HF_HOME="${CACHE_DIR}/huggingface"
    export TRANSFORMERS_CACHE="${CACHE_DIR}/huggingface/hub"
    export HF_DATASETS_CACHE="${CACHE_DIR}/huggingface/datasets"
    export XDG_CACHE_HOME="${CACHE_DIR}/xdg"
    export NLTK_DATA="${CACHE_DIR}/nltk_data"
    export TORCH_HOME="${CACHE_DIR}/torch"
    # 禁止 transformers / HuggingFace 访问外网
    export TRANSFORMERS_OFFLINE=1
    export HF_DATASETS_OFFLINE=1
    export HF_HUB_OFFLINE=1

    log "启动服务（host=${host} port=${port}）..."
    mkdir -p "${LOGS_DIR}"

    # 后台启动 uvicorn
    cd "${APP_DIR}"
    nohup "${VENV_PYTHON}" -m uvicorn main:app \
        --host "${host}" \
        --port "${port}" \
        --workers 1 \
        > "${STDOUT_LOG}" 2> "${STDERR_LOG}" &
    local pid=$!
    echo "${pid}" > "${PID_FILE}"
    log "uvicorn 已启动，PID=${pid}"

    # 探活（等待 /openapi.json 返回 200）
    log "等待服务就绪（最多 60s）..."
    local max_wait=60 waited=0
    while [[ ${waited} -lt ${max_wait} ]]; do
        sleep 3
        waited=$((waited + 3))
        if curl -sf "http://localhost:${port}/openapi.json" -o /dev/null 2>/dev/null; then
            ok "服务已就绪！http://${host}:${port}"
            ok "日志：${STDOUT_LOG}"
            return 0
        fi
        # 检查进程是否意外退出
        if ! kill -0 "${pid}" 2>/dev/null; then
            die "uvicorn 进程已退出，请查看日志：${STDERR_LOG}
  tail -20 ${STDERR_LOG}"
        fi
        echo -n "."
    done
    echo ""
    warn "探活超时（${max_wait}s），服务可能仍在启动中，请手动检查："
    warn "  ./all_in_one.sh status"
    warn "  ./all_in_one.sh logs"
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: stop
# ────────────────────────────────────────────────────────────────────────────
cmd_stop() {
    if [[ ! -f "${PID_FILE}" ]]; then
        warn "未找到 PID 文件，服务可能未运行"
        return 0
    fi

    local pid
    pid="$(cat "${PID_FILE}")"

    if kill -0 "${pid}" 2>/dev/null; then
        log "停止服务（PID=${pid}）..."
        kill "${pid}"
        local waited=0
        while kill -0 "${pid}" 2>/dev/null && [[ ${waited} -lt 15 ]]; do
            sleep 1
            waited=$((waited + 1))
        done
        if kill -0 "${pid}" 2>/dev/null; then
            warn "进程未在 15s 内退出，强制终止 ..."
            kill -9 "${pid}" 2>/dev/null || true
        fi
        ok "服务已停止"
    else
        warn "PID ${pid} 不存在，服务已停止（清理残留文件）"
    fi

    rm -f "${PID_FILE}"
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: status
# ────────────────────────────────────────────────────────────────────────────
cmd_status() {
    local port
    port="$(env_get PORT 8080)"

    echo ""
    echo "  Bundle Root : ${BUNDLE_ROOT}"
    echo "  Config      : ${ENV_FILE}"
    echo "  Logs        : ${LOGS_DIR}"
    echo ""

    if [[ -f "${PID_FILE}" ]]; then
        local pid
        pid="$(cat "${PID_FILE}")"
        if kill -0 "${pid}" 2>/dev/null; then
            echo -e "  Status      : ${GREEN}RUNNING${NC}  (PID=${pid})"
            # 检查端口监听
            if command -v ss &>/dev/null; then
                local listening
                listening="$(ss -tlnp 2>/dev/null | grep ":${port} " || true)"
                if [[ -n "${listening}" ]]; then
                    echo -e "  Port        : ${GREEN}:${port} LISTENING${NC}"
                else
                    echo -e "  Port        : ${YELLOW}:${port} not yet listening${NC}"
                fi
            fi
            # 尝试 HTTP 探活
            if curl -sf "http://localhost:${port}/openapi.json" -o /dev/null 2>/dev/null; then
                echo -e "  HTTP        : ${GREEN}http://localhost:${port} OK${NC}"
            else
                echo -e "  HTTP        : ${YELLOW}http://localhost:${port} not responding yet${NC}"
            fi
        else
            echo -e "  Status      : ${RED}STOPPED${NC}  (stale PID=${pid})"
            rm -f "${PID_FILE}"
        fi
    else
        echo -e "  Status      : ${RED}STOPPED${NC}"
    fi

    echo ""
    if [[ -f "${STDOUT_LOG}" ]]; then
        echo "  Recent stdout (last 5 lines):"
        tail -5 "${STDOUT_LOG}" 2>/dev/null | sed 's/^/    /' || true
    fi
    echo ""
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: logs
# ────────────────────────────────────────────────────────────────────────────
cmd_logs() {
    echo "=== stdout: ${STDOUT_LOG} ==="
    echo "=== stderr: ${STDERR_LOG} ==="
    echo "(Ctrl+C 退出)"
    echo ""
    if command -v tail &>/dev/null; then
        tail -f "${STDOUT_LOG}" "${STDERR_LOG}" 2>/dev/null
    else
        cat "${STDOUT_LOG}" "${STDERR_LOG}" 2>/dev/null
    fi
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: self-test
# ────────────────────────────────────────────────────────────────────────────
cmd_self_test() {
    [[ -f "${VENV_PYTHON}" ]] || die "虚拟环境不存在，请先执行：./all_in_one.sh install"

    local port
    port="$(env_get PORT 8080)"
    local base_url="http://localhost:${port}"

    log "运行自测（base_url=${base_url}）..."
    "${VENV_PYTHON}" "${BUNDLE_ROOT}/self_test.py" --base-url "${base_url}"
}

# ────────────────────────────────────────────────────────────────────────────
# cmd: install_if_needed（内部使用）
# ────────────────────────────────────────────────────────────────────────────
install_if_needed() {
    if [[ ! -f "${INSTALLED_FLAG}" ]]; then
        log "首次运行，自动执行 install ..."
        cmd_install
    else
        # 配置文件可能被用户修改，重新同步
        [[ -f "${ENV_FILE}" ]] && cp "${ENV_FILE}" "${APP_DIR}/.env"
        ok "已安装（$(cat "${INSTALLED_FLAG}" | grep installed_at | cut -d= -f2)），跳过 install"
    fi
}

# ────────────────────────────────────────────────────────────────────────────
# 主入口
# ────────────────────────────────────────────────────────────────────────────
CMD="${1:-up}"

case "${CMD}" in
    up)
        install_if_needed
        cmd_start
        ;;
    install)
        cmd_install
        ;;
    start)
        cmd_start
        ;;
    stop)
        cmd_stop
        ;;
    restart)
        cmd_stop || true
        sleep 1
        cmd_start
        ;;
    status)
        cmd_status
        ;;
    logs)
        cmd_logs
        ;;
    self-test|selftest|test)
        cmd_self_test
        ;;
    help|--help|-h)
        echo ""
        echo "用法：./all_in_one.sh [命令]"
        echo ""
        echo "命令："
        echo "  (无参) / up    按需安装 + 启动 + 探活"
        echo "  install        创建 venv、离线安装依赖、生成配置"
        echo "  start          启动服务"
        echo "  stop           停止服务"
        echo "  restart        重启服务"
        echo "  status         查看运行状态"
        echo "  logs           实时查看日志"
        echo "  self-test      执行最小验收自测"
        echo "  help           显示此帮助"
        echo ""
        echo "配置文件：${ENV_FILE}"
        echo "日志目录：${LOGS_DIR}"
        echo ""
        ;;
    *)
        die "未知命令：${CMD}，执行 ./all_in_one.sh help 查看帮助"
        ;;
esac
