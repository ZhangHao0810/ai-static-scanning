# API 离线 Linux 部署说明

本文档面向交付方运维人员，说明如何在**内网 Linux 裸机**上通过离线部署包启动 `ai-scanner` `/v1/*` API 服务。

---

## 一、概述

本部署包采用"源码快照 + Linux 便携 Python 运行时 + 离线依赖 wheelhouse + 预热模型缓存"方案，
内网机器**无需外网连接、无需预装 Python、无需 Docker**，只需执行一条命令即可完成安装与启动。

**最小验收能力**：

| 接口 | 引擎 | 离线可用 |
|------|------|----------|
| `POST /v1/scans/prompt` | `llm_guard` | **是** |
| `POST /v1/scans/skills` | `skill_scanner` | **是** |
| `POST /v1/scans/prompt` | `nova` | 取决于是否配置内网 LLM |
| `POST /v1/scans/mcp` | — | 需要外网（远程 URL 扫描） |

---

## 二、前提条件

### 外网构建机（打包环境）

- OS：Linux x86_64
- 已安装：`bash` `curl` `git` `tar` `gzip` `rsync`
- 可访问外网（下载 Python 运行时 + pip 依赖）
- 已克隆本仓库并初始化 submodule：

  ```bash
  git clone <repo-url> ai-security-static-scanner
  cd ai-security-static-scanner
  git submodule update --init --recursive
  ```

### 内网目标机（部署环境）

- OS：Linux x86_64
- 已安装：`bash` `tar` `gzip` `mkdir` `rm` `ps` `kill` `curl`
- **无需** Python、pip、Docker、网络访问
- 目标端口（默认 8080）未被占用

---

## 三、外网构建（打包步骤）

在外网 Linux 构建机上执行：

```bash
# 进入仓库根目录
cd ai-security-static-scanner

# 运行构建脚本（约需 10~30 分钟，主要耗时在 torch 模型下载）
bash deploy/linux_offline/build_bundle.sh
```

构建完成后，产物在：

```
deploy/linux_offline/dist/ai-scanner-linux-offline-YYYYMMDD.tar.gz
```

构建日志默认落盘到：

```
deploy/linux_offline/logs/build_bundle-YYYYMMDD-HHMMSS.log
```

> **注意**：
> - 构建过程会从 GitHub 下载 Python 3.11 运行时（约 30MB）
> - 会下载全量运行依赖；当前默认使用 CPU-only torch profile，避免把整套 CUDA wheel 带进交付包
> - 会下载 llm_guard 模型（约 500MB~1GB）
> - 如构建机受限，可参考附录"构建机网络受限处理"
> - 如 SSH 会话中断，可重新登录后通过 `tail -f deploy/linux_offline/logs/build_bundle-*.log` 继续追踪

---

## 四、内网解压与启动

将 tar.gz 传输到内网目标机后：

```bash
# 解压
tar xzf ai-scanner-linux-offline-YYYYMMDD.tar.gz

# 进入部署目录
cd ai-scanner-linux-offline

# 一键安装并启动（首次执行需 1~3 分钟）
./all_in_one.sh
```

看到如下输出表示启动成功：

```
[ok]   服务已就绪！http://0.0.0.0:8080
[ok]   日志：logs/server.stdout.log
```

---

## 五、配置文件说明

配置文件位于：**`config/service.env`**（首次运行自动从模板生成）

```bash
# 编辑配置
vi config/service.env

# 修改后重启生效
./all_in_one.sh restart
```

### 关键配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `HOST` | `0.0.0.0` | 监听地址 |
| `PORT` | `8080` | 服务端口 |
| `MAX_UPLOAD_SIZE` | `52428800`（50MB）| ZIP 上传最大字节数 |
| `SCAN_TIMEOUT` | `300` | 单次扫描超时（秒）|
| `API_AUTH_ENABLED` | `false` | 是否开启 API Key 鉴权 |
| `API_KEYS` | 空 | API Key 列表（逗号分隔）|
| `LLM_API_KEY` | 空 | LLM 接入 Key（默认示例为智谱 GLM）|
| `LLM_BASE_URL` | `https://open.bigmodel.cn/api/paas/v4/` | LLM 接入地址（默认示例为智谱 GLM OpenAI 兼容入口）|
| `LLM_API_VERSION` | 空 | Azure / 部分网关需要的 API 版本 |
| `LLM_MODEL` | `glm-4-flashx-250414` | 共享 LLM 模型名（skills / mcp / nova 共用） |
| `LLM_EVALUATOR` | `openai` | nova 使用的 evaluator 类型；智谱 GLM 这类 OpenAI 兼容网关应保持 `openai` |

### 修改服务端口

```bash
# 编辑配置
sed -i 's/^PORT=.*/PORT=9090/' config/service.env

# 重启
./all_in_one.sh restart
```

### 开启鉴权

```bash
# 编辑 config/service.env
API_AUTH_ENABLED=true
API_KEYS=your-secret-key-1,your-secret-key-2

# 调用时在 Header 中携带
curl -H "X-API-Key: your-secret-key-1" http://localhost:8080/openapi.json
```

---

## 六、数据库位置

扫描任务记录存储在 SQLite 数据库：

```
data/scans.db
```

相对于 bundle 根目录（即 `app/ai-scanner/data/scans.db` 的软链接或等价路径）。

备份：
```bash
cp data/scans.db data/scans.db.bak
```

---

## 七、日志查看

```bash
# 实时查看（Ctrl+C 退出）
./all_in_one.sh logs

# 直接查看文件
tail -100 logs/server.stdout.log
tail -100 logs/server.stderr.log
```

日志文件位置：

```
logs/server.stdout.log   # 服务主日志
logs/server.stderr.log   # 错误与异常日志
```

---

## 八、all_in_one.sh 命令参考

```bash
./all_in_one.sh              # 无参：等价于 up（首选）
./all_in_one.sh up           # 按需安装 + 启动 + 探活
./all_in_one.sh install      # 仅安装（创建 venv、pip 离线安装、生成配置）
./all_in_one.sh start        # 仅启动服务
./all_in_one.sh stop         # 停止服务
./all_in_one.sh restart      # 重启服务（stop → start）
./all_in_one.sh status       # 查看运行状态（进程/端口/日志）
./all_in_one.sh logs         # 实时查看日志
./all_in_one.sh self-test    # 执行最小验收自测
./all_in_one.sh help         # 帮助
```

---

## 九、最小验收自测

服务启动后执行：

```bash
./all_in_one.sh self-test
```

自测内容：
1. `GET /openapi.json` → HTTP 200
2. `POST /v1/scans/prompt` with `engines=["llm_guard"]` → completed
3. `POST /v1/scans/skills` with `engines=["skill_scanner"]` → completed（动态生成最小 ZIP）

全部通过示例输出：

```
════════════════════════════════════════════════════
  ai-scanner 自测  base_url=http://localhost:8080
════════════════════════════════════════════════════

  ✓ GET /openapi.json  —  openapi=3.1.0 title=AI Security Scanner
  ✓ POST /v1/scans/prompt (llm_guard)  —  status=completed result.status=no_findings
  ✓ POST /v1/scans/skills (skill_scanner)  —  status=completed result.status=no_findings

────────────────────────────────────────────────────
  自测通过：3/3 项
```

也可手动通过 curl 验证：

```bash
# 1. OpenAPI 文档
curl http://localhost:8080/openapi.json | python3 -m json.tool | head -10

# 2. Prompt 请求体字段以 /openapi.json 为准，当前使用 `text`，不是 `prompt`
# 2. Prompt 同步扫描
curl -X POST http://localhost:8080/v1/scans/prompt \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello world", "engines": ["llm_guard"]}'

# 3. Skills 异步扫描（需先准备一个 skill zip 文件）
curl -X POST http://localhost:8080/v1/scans/skills \
  -F "file=@my_skill.zip" \
  -F "engines=skill_scanner"
# 返回 scan_id，通过以下接口查询结果
curl http://localhost:8080/v1/scans/<scan_id>
curl http://localhost:8080/v1/scans/<scan_id>/result
```

---

## 十、离线运行能力边界

本部署包设计目标是在**内网无外网访问**条件下，提供以下最小可用能力：

### 完全离线可用

- `POST /v1/scans/prompt`（`engines=["llm_guard"]`）
  - llm_guard 模型已在构建阶段预热并打包进 bundle
  - 运行时不访问 HuggingFace 或任何外部网络
- `POST /v1/scans/skills`（`engines=["skill_scanner"]`）
  - skill_scanner 是纯本地 YARA 规则静态分析，无外部依赖

### 依赖内网 LLM 配置

- `POST /v1/scans/prompt`（`engines=["nova"]` 或 nova 参与的混合扫描）
  - nova 需要调用 LLM API，须在 `config/service.env` 中配置可访问的内网 LLM 地址
  - 内网 LLM 未配置时此路径失败，**不影响 llm_guard 路径**

### 需要外网（不纳入离线包自测）

- `POST /v1/scans/mcp`
  - MCP 扫描是对**远程 URL** 的扫描，服务端需能访问目标 URL
  - 安全策略会阻止扫描 `localhost`、私网段、保留地址
  - 内网离线环境下此接口受限，不作为必过验收项

---

## 十一、常见问题

### Q: 服务启动后 /openapi.json 返回 503 或连接拒绝

```bash
# 查看启动日志
tail -50 logs/server.stderr.log

# 常见原因：
# 1. 端口被占用 → 修改 config/service.env 中的 PORT
# 2. 依赖未完整安装 → 执行 ./all_in_one.sh install 重试
# 3. app/.env 配置异常 → 检查 config/service.env 格式
```

### Q: llm_guard 扫描报错 "model not found" 或尝试下载

```bash
# 说明构建阶段 warmup 不完整，检查 runtime/cache/ 目录
ls -lh runtime/cache/huggingface/hub/

# 若缓存目录为空，需要在外网构建机上重新构建
```

### Q: skill_scanner 扫描返回错误

```bash
# 确认 ZIP 文件格式正确
# skill_scanner 期望 ZIP 中包含 .md / .yaml / .py 等 skill 文件
# 查看错误详情
curl http://localhost:8080/v1/scans/<scan_id>
```

### Q: 重新安装（清理后重装）

```bash
# 停止服务
./all_in_one.sh stop

# 删除安装标记和 venv
rm -rf runtime/venv run/.installed

# 重新安装
./all_in_one.sh install
./all_in_one.sh start
```

---

## 十二、构建产物说明（manifest.json）

每个离线包根目录包含 `manifest.json`，记录构建信息：

```json
{
  "build_time": "2026-04-02T10:00:00Z",
  "bundle_name": "ai-scanner-linux-offline",
  "target_platform": "linux-x86_64",
  "python_version": "Python 3.11.12",
  "commits": {
    "ai-security-static-scanner": "abc1234...",
    "llm-guard": "def5678...",
    "skill-scanner": "ghi9012...",
    "mcp-scanner": "jkl3456...",
    "nova-proximity": "mno7890..."
  },
  "wheelhouse_count": 312
}
```

用于追溯交付版本、定位问题。

---

## 附录：构建机网络受限处理

若构建机无法访问 GitHub releases 下载 python-build-standalone，可手动下载后放置于：

```
deploy/linux_offline/build/python-runtime/cpython-3.11.*-x86_64-unknown-linux-gnu-install_only.tar.gz
```

构建脚本会自动检测缓存，跳过下载步骤。

下载地址（在可访问机器上执行）：
```
https://github.com/astral-sh/python-build-standalone/releases/tag/20250409
文件名：cpython-3.11.12+20250409-x86_64-unknown-linux-gnu-install_only.tar.gz
```
